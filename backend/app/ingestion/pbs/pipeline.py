"""Staged transactional ingestion pipeline for authentic PBS Weekly SPI Excel files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.downloader import compute_sha256
from app.ingestion.pbs.excel_parser import PBSExcelParser
from app.ingestion.pbs.mapper import (
    PBS_OFFICIAL_CITIES,
    map_pbs_commodity,
    reconcile_pbs_cities,
)
from app.models.base import utcnow
from app.models.pricing import DataSource, IngestionRun, PriceObservation, SourceDocument
from app.services.price_change_service import emit_price_snapshot_events
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import (
    FinancialValidationError,
    compute_normalized_unit_price,
    pkr_to_minor,
)


@dataclass
class PBSImportReport:
    file_name: str
    content_hash: str
    observation_date: str
    dry_run: bool
    duplicate_document: bool
    cities_reconciled: int
    records_processed: int = 0
    records_inserted: int = 0
    records_skipped_duplicate: int = 0
    records_unmapped: int = 0
    records_rejected: int = 0
    events_emitted: int = 0
    rejection_samples: list[dict[str, str | int]] = field(default_factory=list)


def import_pbs_excel_file(
    db: Session,
    file_path: Path,
    *,
    document_url: str | None = None,
    dry_run: bool = False,
) -> PBSImportReport:
    """Run the 9-stage PBS ingestion pipeline with dry-run and duplicate protection."""
    # Stage 1: Document validation & SHA-256 hash
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"PBS file not found: {file_path}")
    raw_bytes = file_path.read_bytes()
    content_hash = compute_sha256(raw_bytes)

    # Stage 2 & 3: Schema validation & row extraction
    parser = PBSExcelParser()
    try:
        parsed = parser.parse_file(file_path)
    except Exception as exc:
        if not dry_run:
            if db.get(DataSource, "pbs_spi") is not None:
                db.add(
                    IngestionRun(
                        data_source_id="pbs_spi",
                        status="failed",
                        completed_at=utcnow(),
                        error_summary=f"{type(exc).__name__}: {str(exc)[:300]}",
                    )
                )
                db.commit()
        raise
    converter = UnitConverter()

    report = PBSImportReport(
        file_name=file_path.name,
        content_hash=content_hash,
        observation_date=parsed.observation_date.isoformat(),
        dry_run=dry_run,
        duplicate_document=False,
        cities_reconciled=0,
        records_rejected=len(parsed.rejected),
        rejection_samples=parsed.rejected[:15],
    )

    # Check if this exact document hash was already imported
    existing_doc = db.scalar(
        select(SourceDocument).where(
            SourceDocument.data_source_id == "pbs_spi",
            SourceDocument.content_hash == content_hash,
        )
    )
    if existing_doc is not None:
        report.duplicate_document = True

    if dry_run:
        for raw_row in parsed.rows:
            mapping = map_pbs_commodity(raw_row.original_description)
            if not mapping:
                report.records_unmapped += 1
                continue
            city_meta = PBS_OFFICIAL_CITIES.get(raw_row.pbs_city_code)
            if not city_meta:
                report.records_rejected += 1
                continue
            for kind, val in (
                ("PBS_MINIMUM", raw_row.min_pkr),
                ("PBS_AVERAGE", raw_row.avg_pkr),
                ("PBS_MAXIMUM", raw_row.max_pkr),
            ):
                if val is None:
                    continue
                report.records_processed += 1
                dedup = (
                    f"pbs_spi:{parsed.observation_date.isoformat()}:{city_meta['id']}:"
                    f"{mapping.canonical_product_id}:{raw_row.item_number}:{kind}"
                )
                exists = db.scalar(
                    select(PriceObservation.id).where(PriceObservation.dedup_key == dedup)
                )
                if exists:
                    report.records_skipped_duplicate += 1
                else:
                    report.records_inserted += 1
        return report

    # Ensure pbs_spi data source exists
    ds = db.get(DataSource, "pbs_spi")
    if ds is None:
        ds = DataSource(
            id="pbs_spi",
            source_name="Pakistan Bureau of Statistics (PBS) — Weekly SPI",
            source_type="official_survey",
            official_url="https://www.pbs.gov.pk/price-statistics/",
            access_method="https_excel_annexure",
            verification_status="verified_official",
            freshness_policy="weekly",
        )
        db.add(ds)
        db.flush()
    else:
        ds.verification_status = "verified_official"
        ds.access_method = "https_excel_annexure"

    # Reconcile official PBS cities
    report.cities_reconciled = reconcile_pbs_cities(
        db, [code for _, code in parsed.cities_found]
    )

    if existing_doc is None:
        doc = SourceDocument(
            data_source_id="pbs_spi",
            document_url=document_url,
            document_title=f"PBS Weekly SPI Appendix-A ({parsed.observation_date.isoformat()})",
            publication_date=parsed.observation_date,
            content_hash=content_hash,
            file_type="xlsx",
            parser_version=parsed.parser_version,
            verification_status="verified_official",
        )
        db.add(doc)
        db.flush()
    else:
        doc = existing_doc

    run = IngestionRun(
        data_source_id="pbs_spi",
        source_document_id=doc.id,
        status="started",
    )
    db.add(run)
    db.flush()

    try:
        # Stage 4–8: Mapping, Unit Normalization, Price Validation, Dedup, Transactional Insert
        for raw_row in parsed.rows:
            mapping = map_pbs_commodity(raw_row.original_description)
            if not mapping:
                report.records_unmapped += 1
                continue
            city_meta = PBS_OFFICIAL_CITIES.get(raw_row.pbs_city_code)
            if not city_meta:
                report.records_rejected += 1
                continue

            try:
                norm_meas = converter.to_canonical(
                    mapping.package_quantity, mapping.package_unit
                )
            except UnitConversionError as exc:
                report.records_rejected += 1
                report.rejection_samples.append(
                    {"row": raw_row.source_row, "item": raw_row.original_description, "reason": str(exc)}
                )
                continue

            source_ref = (
                f"{file_path.name}#Appendix-A:R{raw_row.source_row} | "
                f"Item {raw_row.item_number}: {raw_row.original_description}"
            )

            for kind, val in (
                ("PBS_MINIMUM", raw_row.min_pkr),
                ("PBS_AVERAGE", raw_row.avg_pkr),
                ("PBS_MAXIMUM", raw_row.max_pkr),
            ):
                if val is None:
                    continue
                report.records_processed += 1
                try:
                    minor = pkr_to_minor(val, allow_negative=False, field_name=kind)
                    norm_unit_price = compute_normalized_unit_price(
                        minor, norm_meas.normalized_quantity
                    )
                except FinancialValidationError as exc:
                    report.records_rejected += 1
                    report.rejection_samples.append(
                        {"row": raw_row.source_row, "item": raw_row.original_description, "reason": str(exc)}
                    )
                    continue

                dedup = (
                    f"pbs_spi:{parsed.observation_date.isoformat()}:{city_meta['id']}:"
                    f"{mapping.canonical_product_id}:{raw_row.item_number}:{kind}"
                )
                exists = db.scalar(
                    select(PriceObservation.id).where(PriceObservation.dedup_key == dedup)
                )
                if exists:
                    report.records_skipped_duplicate += 1
                    continue

                db.add(
                    PriceObservation(
                        canonical_product_id=mapping.canonical_product_id,
                        city_id=city_meta["id"],
                        data_source_id="pbs_spi",
                        source_document_id=doc.id,
                        source_reference=source_ref,
                        price_kind=kind,
                        amount_minor=minor,
                        currency="PKR",
                        original_package_quantity=mapping.package_quantity,
                        original_package_unit=mapping.package_unit,
                        normalized_quantity=norm_meas.normalized_quantity,
                        normalized_unit=norm_meas.normalized_unit,
                        normalized_unit_price=norm_unit_price,
                        observation_date=parsed.observation_date,
                        availability_status="unknown",
                        verification_status="verified_official",
                        match_classification=mapping.match_classification,
                        is_demo=False,
                        dedup_key=dedup,
                    )
                )
                report.records_inserted += 1

        run.records_processed = report.records_processed
        run.records_inserted = report.records_inserted
        run.records_rejected = report.records_rejected
        run.status = "completed"
        run.completed_at = utcnow()

        if report.records_inserted > 0:
            report.events_emitted = emit_price_snapshot_events(
                db,
                data_source_id="pbs_spi",
                source_document_id=doc.id,
                observation_date=parsed.observation_date,
                records_inserted=report.records_inserted,
            )

        db.commit()
        return report
    except Exception as exc:
        db.rollback()
        if db.get(DataSource, "pbs_spi") is not None:
            db.add(
                IngestionRun(
                    data_source_id="pbs_spi",
                    status="failed",
                    completed_at=utcnow(),
                    error_summary=f"{type(exc).__name__}: {str(exc)[:300]}",
                )
            )
            db.commit()
        raise exc
