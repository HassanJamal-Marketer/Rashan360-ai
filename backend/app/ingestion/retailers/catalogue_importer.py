"""Transactional retailer catalogue importer (supports live connectors + authorized manual CSV/JSON)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.retailers.base import (
    RawRetailRecord,
    RetailImportSummary,
)
from app.ingestion.retailers.normalizer import (
    RetailNormalizationError,
    RetailProductNormalizer,
)
from app.ingestion.retailers.validator import validate_raw_retail_record
from app.models.base import utcnow
from app.models.catalog import Brand, City, ProductVariant, Retailer, Store
from app.models.pricing import DataSource, IngestionRun, PriceObservation, SourceDocument
from app.services.events import record_household_event
from app.utils.finance import minor_to_pkr_str


def _parse_optional_decimal(val: Any) -> Decimal | None:
    if val is None or str(val).strip() == "":
        return None
    try:
        return Decimal(str(val).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value '{val}'") from exc


def _parse_optional_date(val: Any) -> date | None:
    if val is None or str(val).strip() == "":
        return None
    return date.fromisoformat(str(val).strip())


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "y"}


def load_manual_csv_records(csv_bytes: bytes) -> tuple[list[RawRetailRecord], list[dict[str, Any]]]:
    """Parse an authorized manual retail catalogue CSV into RawRetailRecords + parse errors."""
    text = csv_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    records: list[RawRetailRecord] = []
    errors: list[dict[str, Any]] = []

    for row_num, row in enumerate(reader, start=2):
        try:
            adv_price = _parse_optional_decimal(row.get("advertised_price"))
            if adv_price is None:
                raise ValueError("Missing advertised_price")
            obs_date = _parse_optional_date(row.get("observation_date"))
            if obs_date is None:
                raise ValueError("Missing observation_date")
            pkg_qty = _parse_optional_decimal(row.get("package_quantity"))
            reg_price = _parse_optional_decimal(row.get("regular_price"))
            promo_price = _parse_optional_decimal(row.get("promo_price"))
            min_qty = _parse_optional_decimal(row.get("minimum_quantity"))
            offer_start = _parse_optional_date(row.get("offer_start"))
            offer_end = _parse_optional_date(row.get("offer_end"))
            pkg_count_raw = (row.get("package_count") or "1").strip()
            pkg_count = int(pkg_count_raw) if pkg_count_raw else 1

            records.append(
                RawRetailRecord(
                    retailer_name=(row.get("retailer_name") or "").strip(),
                    retailer_product_id=(row.get("retailer_product_id") or "").strip(),
                    original_product_name=(row.get("product_name") or "").strip(),
                    city=(row.get("city") or "").strip(),
                    location_scope=(row.get("location_scope") or "LOCATION_UNKNOWN").strip(),
                    advertised_price_pkr=adv_price,
                    observation_date=obs_date,
                    currency=(row.get("currency") or "PKR").strip().upper(),
                    store_name=(row.get("store_name") or "").strip() or None,
                    brand=(row.get("brand") or "").strip() or None,
                    specification=(row.get("specification") or "").strip() or None,
                    grade=(row.get("grade") or "").strip() or None,
                    package_quantity=pkg_qty,
                    package_unit=(row.get("package_unit") or "").strip() or None,
                    package_count=max(1, pkg_count),
                    barcode=(row.get("barcode") or "").strip() or None,
                    regular_price_pkr=reg_price,
                    promo_price_pkr=promo_price,
                    availability=(row.get("availability") or "unknown").strip().lower(),
                    offer_start=offer_start,
                    offer_end=offer_end,
                    offer_conditions=(row.get("offer_conditions") or "").strip() or None,
                    minimum_quantity=min_qty,
                    is_membership_only=_parse_bool(row.get("is_membership_only")),
                    is_coupon_dependent=_parse_bool(row.get("is_coupon_dependent")),
                    product_url=(row.get("source_url") or "").strip() or None,
                    source_document_reference=(row.get("source_document_reference") or "").strip() or None,
                    verification_status="manual_retail_import",
                )
            )
        except Exception as exc:
            errors.append({"row": row_num, "reason": str(exc), "raw": dict(row)})
    return records, errors


def load_manual_json_records(json_bytes: bytes) -> tuple[list[RawRetailRecord], list[dict[str, Any]]]:
    """Parse an authorized manual retail catalogue JSON list into RawRetailRecords + parse errors."""
    payload = json.loads(json_bytes.decode("utf-8"))
    items = payload if isinstance(payload, list) else payload.get("items", [])
    records: list[RawRetailRecord] = []
    errors: list[dict[str, Any]] = []
    for idx, row in enumerate(items, start=1):
        try:
            adv_price = _parse_optional_decimal(row.get("advertised_price"))
            if adv_price is None:
                raise ValueError("Missing advertised_price")
            obs_date = _parse_optional_date(row.get("observation_date"))
            if obs_date is None:
                raise ValueError("Missing observation_date")
            records.append(
                RawRetailRecord(
                    retailer_name=str(row.get("retailer_name") or "").strip(),
                    retailer_product_id=str(row.get("retailer_product_id") or "").strip(),
                    original_product_name=str(row.get("product_name") or "").strip(),
                    city=str(row.get("city") or "").strip(),
                    location_scope=str(row.get("location_scope") or "LOCATION_UNKNOWN").strip(),
                    advertised_price_pkr=adv_price,
                    observation_date=obs_date,
                    currency=str(row.get("currency") or "PKR").strip().upper(),
                    store_name=str(row.get("store_name") or "").strip() or None,
                    brand=str(row.get("brand") or "").strip() or None,
                    specification=str(row.get("specification") or "").strip() or None,
                    grade=str(row.get("grade") or "").strip() or None,
                    package_quantity=_parse_optional_decimal(row.get("package_quantity")),
                    package_unit=str(row.get("package_unit") or "").strip() or None,
                    package_count=max(1, int(row.get("package_count") or 1)),
                    barcode=str(row.get("barcode") or "").strip() or None,
                    regular_price_pkr=_parse_optional_decimal(row.get("regular_price")),
                    promo_price_pkr=_parse_optional_decimal(row.get("promo_price")),
                    availability=str(row.get("availability") or "unknown").strip().lower(),
                    offer_start=_parse_optional_date(row.get("offer_start")),
                    offer_end=_parse_optional_date(row.get("offer_end")),
                    offer_conditions=str(row.get("offer_conditions") or "").strip() or None,
                    minimum_quantity=_parse_optional_decimal(row.get("minimum_quantity")),
                    is_membership_only=_parse_bool(row.get("is_membership_only")),
                    is_coupon_dependent=_parse_bool(row.get("is_coupon_dependent")),
                    product_url=str(row.get("source_url") or "").strip() or None,
                    source_document_reference=str(row.get("source_document_reference") or "").strip() or None,
                    verification_status="manual_retail_import",
                )
            )
        except Exception as exc:
            errors.append({"row": idx, "reason": str(exc), "raw": row})
    return records, errors


class RetailCatalogueImporter:
    """Transactional retail price importer with deduplication, variant tracking, and price-change events."""

    def __init__(self) -> None:
        self.normalizer = RetailProductNormalizer()

    def _resolve_city(self, db: Session, city_name: str) -> City | None:
        low = city_name.strip().lower()
        city = db.get(City, low)
        if city:
            return city
        return db.scalar(select(City).where(City.canonical_name.ilike(city_name.strip())))

    def _get_or_create_brand(self, db: Session, brand_name: str | None) -> Brand | None:
        if not brand_name or not brand_name.strip():
            return None
        clean = brand_name.strip()
        norm = clean.lower()
        existing = db.scalar(select(Brand).where(Brand.normalized_name == norm))
        if existing:
            return existing
        brand = Brand(canonical_name=clean, normalized_name=norm)
        db.add(brand)
        db.flush()
        return brand

    def _get_or_create_variant(
        self,
        db: Session,
        *,
        canonical_product_id: str,
        brand: Brand | None,
        variant_name: str,
        package_quantity: Decimal,
        package_unit: str,
        normalized_quantity: Decimal,
        normalized_unit: str,
        barcode: str | None,
        specification: str | None,
        grade: str | None,
    ) -> ProductVariant:
        brand_id = brand.id if brand else None
        existing = db.scalar(
            select(ProductVariant).where(
                ProductVariant.canonical_product_id == canonical_product_id,
                ProductVariant.brand_id == brand_id,
                ProductVariant.variant_name == variant_name,
                ProductVariant.package_quantity == package_quantity,
                ProductVariant.package_unit == package_unit,
            )
        )
        if existing:
            return existing
        variant = ProductVariant(
            canonical_product_id=canonical_product_id,
            brand_id=brand_id,
            variant_name=variant_name,
            package_quantity=package_quantity,
            package_unit=package_unit,
            normalized_quantity=normalized_quantity,
            normalized_unit=normalized_unit,
            barcode=barcode,
            specification=specification,
            grade=grade,
            verification_status="retailer_advertised",
        )
        db.add(variant)
        db.flush()
        return variant

    def _get_or_create_store(
        self,
        db: Session,
        *,
        retailer_name: str,
        store_name: str | None,
        city: City,
        location_scope: str,
    ) -> Store:
        retailer = db.scalar(select(Retailer).where(Retailer.name.ilike(retailer_name.strip())))
        if not retailer:
            retailer = Retailer(
                name=retailer_name.strip(),
                retailer_type="online_store" if location_scope == "DELIVERY_AREA_VERIFIED" else "supermarket",
                access_policy_status="manual_authorized",
                verification_status="manual_verified",
            )
            db.add(retailer)
            db.flush()

        target_branch = store_name or f"{retailer.name} — {city.canonical_name}"
        store = db.scalar(
            select(Store).where(
                Store.retailer_id == retailer.id,
                Store.city_id == city.id,
                Store.branch_name == target_branch,
            )
        )
        if store:
            return store

        ver_status = (
            "physical_branch_verified"
            if location_scope == "BRANCH_VERIFIED"
            else "online_delivery_verified"
            if location_scope == "DELIVERY_AREA_VERIFIED"
            else "national_online_only"
            if location_scope == "NATIONAL_ONLINE"
            else "unknown"
        )
        store = Store(
            retailer_id=retailer.id,
            city_id=city.id,
            branch_name=target_branch,
            location_verification_status=ver_status,
            last_verified_at=utcnow(),
        )
        db.add(store)
        db.flush()
        return store

    def import_records(
        self,
        db: Session,
        records: list[RawRetailRecord],
        *,
        data_source_id: str,
        retailer_name: str,
        document_title: str,
        document_url: str | None,
        raw_content_bytes: bytes,
        file_type: str = "json",
        parser_version: str = "retail_importer_v1",
        dry_run: bool = False,
        validate_only: bool = False,
        pre_rejected: list[dict[str, Any]] | None = None,
    ) -> RetailImportSummary:
        summary = RetailImportSummary(
            data_source_id=data_source_id,
            retailer_name=retailer_name,
            parser_version=parser_version,
            status="completed",
            dry_run=dry_run or validate_only,
            rejected_rows=list(pre_rejected or []),
        )
        summary.records_rejected = len(summary.rejected_rows)

        content_hash = hashlib.sha256(raw_content_bytes).hexdigest()

        # Ensure data source exists
        ds = db.get(DataSource, data_source_id)
        if not ds and not (dry_run or validate_only):
            ds = DataSource(
                id=data_source_id,
                source_name=f"{retailer_name} — Retailer Catalogue",
                source_type="retailer_catalogue",
                official_url=document_url,
                access_method="authorized_connector_or_manual",
                verification_status="retailer_advertised",
                freshness_policy="daily_or_manual",
            )
            db.add(ds)
            db.flush()

        # Validate & normalize all records first
        accepted: list[tuple[RawRetailRecord, Any, City]] = []
        seen_batch_keys: set[str] = set()

        for raw in records:
            summary.records_processed += 1
            vr = validate_raw_retail_record(raw)
            if not vr.is_valid:
                summary.records_rejected += 1
                summary.rejected_rows.append(
                    {
                        "retailer_product_id": raw.retailer_product_id,
                        "product_name": raw.original_product_name,
                        "reasons": list(vr.reasons),
                    }
                )
                continue

            city = self._resolve_city(db, raw.city)
            if not city:
                summary.records_rejected += 1
                summary.rejected_rows.append(
                    {
                        "retailer_product_id": raw.retailer_product_id,
                        "product_name": raw.original_product_name,
                        "reasons": [f"unknown_city:{raw.city}"],
                    }
                )
                continue

            try:
                norm = self.normalizer.normalize_record(db, raw)
            except RetailNormalizationError as exc:
                summary.records_rejected += 1
                summary.rejected_rows.append(
                    {
                        "retailer_product_id": raw.retailer_product_id,
                        "product_name": raw.original_product_name,
                        "reasons": [str(exc)],
                    }
                )
                continue

            if norm.canonical_product_id is None:
                summary.unmapped_review_count += 1
                summary.unmapped_rows.append(
                    {
                        "retailer_product_id": raw.retailer_product_id,
                        "product_name": raw.original_product_name,
                        "brand": raw.brand,
                        "match_classification": norm.match_classification,
                        "reason": "unmapped_or_requires_review",
                    }
                )
                continue

            dedup_key = (
                f"retail:{data_source_id}:{city.id}:{raw.location_scope}:"
                f"{raw.retailer_product_id}:{raw.observation_date.isoformat()}:"
                f"{int(raw.is_membership_only)}:{int(raw.is_coupon_dependent)}"
            )
            if dedup_key in seen_batch_keys:
                summary.records_skipped_duplicate += 1
                continue
            seen_batch_keys.add(dedup_key)
            accepted.append((raw, norm, city))

        if dry_run or validate_only:
            summary.records_inserted = len(accepted)
            return summary

        # Transactional persistence
        try:
            existing_doc = db.scalar(
                select(SourceDocument).where(
                    SourceDocument.data_source_id == data_source_id,
                    SourceDocument.content_hash == content_hash,
                )
            )
            if existing_doc:
                source_doc = existing_doc
            else:
                latest_obs_date = max((r.observation_date for r, _, _ in accepted), default=date.today())
                source_doc = SourceDocument(
                    data_source_id=data_source_id,
                    document_url=document_url,
                    document_title=document_title,
                    publication_date=latest_obs_date,
                    content_hash=content_hash,
                    file_type=file_type,
                    parser_version=parser_version,
                    verification_status="retailer_advertised",
                )
                db.add(source_doc)
                db.flush()

            run = IngestionRun(
                data_source_id=data_source_id,
                source_document_id=source_doc.id,
                status="started",
                records_processed=summary.records_processed,
            )
            db.add(run)
            db.flush()

            changes_detected: list[dict[str, Any]] = []

            for raw, norm, city in accepted:
                dedup_key = (
                    f"retail:{data_source_id}:{city.id}:{raw.location_scope}:"
                    f"{raw.retailer_product_id}:{raw.observation_date.isoformat()}:"
                    f"{int(raw.is_membership_only)}:{int(raw.is_coupon_dependent)}"
                )
                if db.scalar(select(PriceObservation.id).where(PriceObservation.dedup_key == dedup_key)):
                    summary.records_skipped_duplicate += 1
                    continue

                brand = self._get_or_create_brand(db, norm.normalized_brand)
                variant = self._get_or_create_variant(
                    db,
                    canonical_product_id=norm.canonical_product_id,
                    brand=brand,
                    variant_name=raw.original_product_name,
                    package_quantity=norm.package_quantity,
                    package_unit=norm.package_unit,
                    normalized_quantity=norm.normalized_quantity,
                    normalized_unit=norm.normalized_unit,
                    barcode=raw.barcode,
                    specification=raw.specification,
                    grade=raw.grade,
                )
                store = self._get_or_create_store(
                    db,
                    retailer_name=raw.retailer_name,
                    store_name=raw.store_name,
                    city=city,
                    location_scope=raw.location_scope,
                )

                # Detect genuine comparable price change (same product, city, scope, SKU, membership/coupon eligibility)
                prev_obs = db.scalar(
                    select(PriceObservation)
                    .where(
                        PriceObservation.data_source_id == data_source_id,
                        PriceObservation.city_id == city.id,
                        PriceObservation.location_scope == raw.location_scope,
                        PriceObservation.retailer_product_id == raw.retailer_product_id,
                        PriceObservation.is_membership_only == raw.is_membership_only,
                        PriceObservation.is_coupon_dependent == raw.is_coupon_dependent,
                        PriceObservation.observation_date < raw.observation_date,
                        PriceObservation.price_kind == "RETAILER_ADVERTISED",
                    )
                    .order_by(PriceObservation.observation_date.desc())
                    .limit(1)
                )

                obs = PriceObservation(
                    canonical_product_id=norm.canonical_product_id,
                    optional_product_variant_id=variant.id,
                    city_id=city.id,
                    optional_store_id=store.id,
                    data_source_id=data_source_id,
                    source_document_id=source_doc.id,
                    source_reference=raw.source_document_reference or raw.product_url,
                    price_kind="RETAILER_ADVERTISED",
                    amount_minor=norm.amount_minor,
                    currency=raw.currency,
                    original_package_quantity=norm.package_quantity,
                    original_package_unit=norm.package_unit,
                    normalized_quantity=norm.normalized_quantity,
                    normalized_unit=norm.normalized_unit,
                    normalized_unit_price=norm.normalized_unit_price,
                    observation_date=raw.observation_date,
                    validity_start=raw.offer_start,
                    validity_end=raw.offer_end,
                    availability_status=raw.availability.lower(),
                    verification_status=raw.verification_status,
                    match_classification=norm.match_classification,
                    location_scope=raw.location_scope,
                    retailer_product_id=raw.retailer_product_id,
                    original_product_name=raw.original_product_name,
                    brand_name=norm.normalized_brand,
                    product_url=raw.product_url,
                    regular_amount_minor=norm.regular_amount_minor,
                    promo_amount_minor=norm.promo_amount_minor,
                    offer_conditions=raw.offer_conditions,
                    minimum_quantity=raw.minimum_quantity,
                    is_membership_only=raw.is_membership_only,
                    is_coupon_dependent=raw.is_coupon_dependent,
                    package_count=norm.package_count,
                    is_demo=False,
                    dedup_key=dedup_key,
                )
                db.add(obs)
                summary.records_inserted += 1

                if prev_obs and prev_obs.amount_minor != norm.amount_minor:
                    diff_minor = norm.amount_minor - prev_obs.amount_minor
                    pct = (
                        (Decimal(diff_minor) * Decimal("100")) / Decimal(prev_obs.amount_minor)
                    ).quantize(Decimal("0.01"))
                    changes_detected.append(
                        {
                            "retailer_product_id": raw.retailer_product_id,
                            "product_name": raw.original_product_name,
                            "city_id": city.id,
                            "location_scope": raw.location_scope,
                            "previous_pkr": minor_to_pkr_str(prev_obs.amount_minor),
                            "new_pkr": minor_to_pkr_str(norm.amount_minor),
                            "diff_pkr": minor_to_pkr_str(diff_minor),
                            "pct_change": str(pct),
                            "previous_date": prev_obs.observation_date.isoformat(),
                            "new_date": raw.observation_date.isoformat(),
                        }
                    )

            summary.price_changes_detected = len(changes_detected)
            run.status = "completed"
            run.completed_at = utcnow()
            run.records_inserted = summary.records_inserted
            run.records_updated = summary.records_updated
            run.records_rejected = summary.records_rejected

            # Record idempotent event for active households in covered cities if records were inserted
            if summary.records_inserted > 0:
                from app.models.household import Household

                covered_city_ids = {city.id for _, _, city in accepted}
                households = list(
                    db.scalars(
                        select(Household).where(Household.city_id.in_(covered_city_ids))
                    )
                )
                for hh in households:
                    record_household_event(
                        db,
                        household_id=hh.id,
                        event_type="RETAIL_PRICE_SNAPSHOT_IMPORTED",
                        entity_type="source_document",
                        entity_id=source_doc.id,
                        payload={
                            "data_source_id": data_source_id,
                            "retailer_name": retailer_name,
                            "records_inserted": summary.records_inserted,
                            "price_changes_detected": summary.price_changes_detected,
                            "sample_changes": changes_detected[:5],
                        },
                        idempotency_key=f"retail_import:{data_source_id}:{content_hash}:{hh.id}",
                    )

            db.commit()
            summary.source_document_id = source_doc.id
            summary.ingestion_run_id = run.id
            return summary
        except Exception as exc:
            db.rollback()
            # Record failed IngestionRun cleanly without touching previously valid observations
            if db.get(DataSource, data_source_id) is not None:
                failed_run = IngestionRun(
                    data_source_id=data_source_id,
                    status="failed",
                    completed_at=utcnow(),
                    records_processed=summary.records_processed,
                    records_rejected=summary.records_rejected,
                    error_summary=str(exc)[:1000],
                )
                db.add(failed_run)
                db.commit()
                summary.ingestion_run_id = failed_run.id
            summary.status = "failed"
            summary.error_summary = str(exc)
            raise


def import_manual_file(
    db: Session,
    file_path: Path,
    *,
    data_source_id: str = "retailer_manual_import",
    dry_run: bool = False,
    validate_only: bool = False,
) -> RetailImportSummary:
    raw_bytes = file_path.read_bytes()
    ext = file_path.suffix.lower()
    if ext == ".csv":
        records, parse_errors = load_manual_csv_records(raw_bytes)
        ftype = "csv"
    elif ext == ".json":
        records, parse_errors = load_manual_json_records(raw_bytes)
        ftype = "json"
    else:
        raise ValueError(f"Unsupported manual catalogue format '{ext}'. Use .csv or .json.")

    retailer_name = records[0].retailer_name if records else "Manual Retailer Import"
    importer = RetailCatalogueImporter()
    return importer.import_records(
        db,
        records,
        data_source_id=data_source_id,
        retailer_name=retailer_name,
        document_title=f"Manual Retail Catalogue: {file_path.name}",
        document_url=None,
        raw_content_bytes=raw_bytes,
        file_type=ftype,
        parser_version="manual_retail_v1",
        dry_run=dry_run,
        validate_only=validate_only,
        pre_rejected=parse_errors,
    )
