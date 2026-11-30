"""Verified manual CSV importer for official district notified price rules."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.ingestion.downloader import compute_sha256
from app.models.pricing import DataSource, NotifiedPriceRule, SourceDocument
from app.services.product_matcher import ProductMatcher
from app.utils.finance import FinancialValidationError, pkr_to_minor

REQUIRED_CSV_COLUMNS = {
    "authority",
    "notification_reference",
    "source_url",
    "publication_date",
    "district",
    "commodity_name",
    "specification",
    "grade",
    "package_quantity",
    "package_unit",
    "maximum_price_pkr",
    "effective_start",
    "effective_end",
    "verification_status",
}


@dataclass
class NotifiedImportReport:
    file_name: str
    dry_run: bool
    rows_processed: int = 0
    rows_inserted: int = 0
    rows_rejected: int = 0


def import_notified_csv(
    db: Session,
    csv_path: Path,
    *,
    dry_run: bool = False,
) -> NotifiedImportReport:
    """Import verified official district price notifications from a structured CSV."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Notified CSV not found: {csv_path}")

    raw_bytes = csv_path.read_bytes()
    content_hash = compute_sha256(raw_bytes)
    report = NotifiedImportReport(file_name=csv_path.name, dry_run=dry_run)
    matcher = ProductMatcher()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = set(reader.fieldnames or [])
        missing_cols = REQUIRED_CSV_COLUMNS - fieldnames
        if missing_cols:
            raise ValueError(f"Missing required CSV columns: {sorted(missing_cols)}")

        if not dry_run:
            if not db.get(DataSource, "punjab_doi"):
                db.add(
                    DataSource(
                        id="punjab_doi",
                        source_name="Directorate of Industries, Punjab — Official Price Lists",
                        source_type="official_notification",
                        official_url="https://doi.punjab.gov.pk/prices",
                        access_method="verified_manual_csv",
                        verification_status="verified_official",
                        freshness_policy="daily_or_notification",
                    )
                )
                db.flush()

            doc = SourceDocument(
                data_source_id="punjab_doi",
                document_title=f"Manual Verified Notification Import ({csv_path.name})",
                content_hash=content_hash,
                file_type="csv",
                parser_version="notified_csv_v1",
                verification_status="verified_official",
            )
            db.add(doc)
            db.flush()
        else:
            doc = None

        for row in reader:
            report.rows_processed += 1
            try:
                max_minor = pkr_to_minor(row["maximum_price_pkr"], allow_negative=False)
                pkg_qty = Decimal(str(row["package_quantity"]).strip())
                if pkg_qty <= 0:
                    raise FinancialValidationError("package_quantity must be > 0")
                eff_start = date.fromisoformat(row["effective_start"].strip())
                eff_end = (
                    date.fromisoformat(row["effective_end"].strip())
                    if row.get("effective_end", "").strip()
                    else None
                )
                match = matcher.match(db, row["commodity_name"].strip())
                if not match.candidate_product_ids:
                    report.rows_rejected += 1
                    continue

                if not dry_run and doc is not None:
                    db.add(
                        NotifiedPriceRule(
                            source_document_id=doc.id,
                            canonical_product_id=match.candidate_product_ids[0],
                            jurisdiction_type="district",
                            province="Punjab",
                            district=row["district"].strip(),
                            applicable_product_grade=row.get("grade", "").strip() or None,
                            applicable_specification=row.get("specification", "").strip() or None,
                            maximum_price_minor=max_minor,
                            package_quantity=pkg_qty,
                            package_unit=row["package_unit"].strip(),
                            effective_start=eff_start,
                            effective_end=eff_end,
                            verification_status=row["verification_status"].strip() or "unverified",
                        )
                    )
                report.rows_inserted += 1
            except (ValueError, FinancialValidationError):
                report.rows_rejected += 1

    if not dry_run:
        db.commit()
    return report
