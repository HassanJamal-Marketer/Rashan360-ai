"""Phase 4 official price intelligence, history, changes, notified rules, and data-source document endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import CanonicalProduct, City
from app.models.pricing import (
    DataSource,
    NotifiedPriceRule,
    PriceObservation,
    SourceDocument,
)
from app.security.session import get_db
from app.services.freshness_service import evaluate_freshness
from app.services.price_change_service import compute_price_changes
from app.utils.finance import minor_to_pkr_str

router = APIRouter(tags=["prices"])


class PriceRecordOut(BaseModel):
    id: str
    canonical_product_id: str
    product_name: str
    category_id: str
    city_id: str
    city_name: str
    price_kind: str
    amount_minor: int
    amount_pkr: str
    currency: str
    original_package_quantity: str
    original_package_unit: str
    normalized_quantity: str
    normalized_unit: str
    normalized_unit_price: str
    observation_date: date
    publication_date: date | None = None
    source_url: str | None = None
    source_reference: str | None = None
    availability_status: str
    verification_status: str
    freshness_status: str
    is_demo: bool


class LatestCommodityPriceOut(BaseModel):
    canonical_product_id: str
    product_name: str
    category_id: str
    city_id: str
    city_name: str
    original_package_quantity: str
    original_package_unit: str
    normalized_unit: str
    min_pkr: str | None = None
    avg_pkr: str | None = None
    max_pkr: str | None = None
    normalized_avg_unit_price: str | None = None
    observation_date: date
    publication_date: date | None = None
    source_url: str | None = None
    source_reference: str | None = None
    verification_status: str
    freshness_status: str


class PriceHistoryPointOut(BaseModel):
    observation_date: date
    canonical_product_id: str
    product_name: str
    city_id: str
    price_kind: str
    amount_minor: int
    amount_pkr: str
    normalized_unit_price: str
    normalized_unit: str
    source_url: str | None = None


class PriceChangeOut(BaseModel):
    canonical_product_id: str
    city_id: str
    price_kind: str
    normalized_unit: str
    previous_price_pkr: str | None = None
    new_price_pkr: str
    absolute_change_pkr: str | None = None
    percentage_change: str | None = None
    previous_date: date | None = None
    new_date: date
    is_first_observation: bool


class NotifiedRuleOut(BaseModel):
    id: str
    canonical_product_id: str
    district: str
    province: str
    applicable_product_grade: str | None = None
    applicable_specification: str | None = None
    maximum_price_minor: int
    maximum_price_pkr: str
    package_quantity: str
    package_unit: str
    effective_start: date
    effective_end: date | None = None
    verification_status: str


class SourceDocumentOut(BaseModel):
    id: str
    data_source_id: str
    document_url: str | None = None
    document_title: str
    publication_date: date | None = None
    file_type: str
    parser_version: str
    verification_status: str


def _serialize_observation(
    r: PriceObservation,
    products: dict[str, CanonicalProduct],
    cities: dict[str, City],
    docs: dict[str, SourceDocument],
    sources: dict[str, DataSource],
) -> PriceRecordOut:
    prod = products.get(r.canonical_product_id)
    city = cities.get(r.city_id)
    doc = docs.get(r.source_document_id) if r.source_document_id else None
    src = sources.get(r.data_source_id)
    freshness = evaluate_freshness(
        r.observation_date,
        freshness_policy=src.freshness_policy if src else "weekly",
        verification_status=r.verification_status,
    )
    return PriceRecordOut(
        id=r.id,
        canonical_product_id=r.canonical_product_id,
        product_name=prod.canonical_name if prod else r.canonical_product_id,
        category_id=prod.category_id if prod else "other",
        city_id=r.city_id,
        city_name=city.canonical_name if city else r.city_id,
        price_kind=r.price_kind,
        amount_minor=r.amount_minor,
        amount_pkr=minor_to_pkr_str(r.amount_minor),
        currency=r.currency,
        original_package_quantity=str(r.original_package_quantity),
        original_package_unit=r.original_package_unit,
        normalized_quantity=str(r.normalized_quantity),
        normalized_unit=r.normalized_unit,
        normalized_unit_price=str(r.normalized_unit_price),
        observation_date=r.observation_date,
        publication_date=doc.publication_date if doc else None,
        source_url=doc.document_url if doc else (src.official_url if src else None),
        source_reference=r.source_reference,
        availability_status=r.availability_status,
        verification_status=r.verification_status,
        freshness_status=freshness,
        is_demo=r.is_demo,
    )


@router.get("/prices", response_model=list[PriceRecordOut])
def list_prices(
    city_id: str | None = Query(default=None, max_length=64),
    product_id: str | None = Query(default=None, max_length=64),
    category_id: str | None = Query(default=None, max_length=64),
    price_kind: str | None = Query(default=None, max_length=32),
    observation_date: date | None = Query(default=None),
    include_demo: bool = Query(default=False),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[PriceRecordOut]:
    stmt = select(PriceObservation).where(
        PriceObservation.optional_household_id.is_(None)
    )
    if not include_demo:
        stmt = stmt.where(PriceObservation.is_demo.is_(False))
    if city_id:
        stmt = stmt.where(PriceObservation.city_id == city_id)
    if product_id:
        stmt = stmt.where(PriceObservation.canonical_product_id == product_id)
    if category_id:
        cat_prod_ids = db.scalars(
            select(CanonicalProduct.id).where(CanonicalProduct.category_id == category_id)
        ).all()
        stmt = stmt.where(PriceObservation.canonical_product_id.in_(cat_prod_ids))
    if price_kind:
        stmt = stmt.where(PriceObservation.price_kind == price_kind)
    if observation_date:
        stmt = stmt.where(PriceObservation.observation_date == observation_date)

    offset = (page - 1) * page_size
    rows = db.scalars(
        stmt.order_by(
            PriceObservation.observation_date.desc(),
            PriceObservation.canonical_product_id.asc(),
        )
        .offset(offset)
        .limit(page_size)
    ).all()

    products = {p.id: p for p in db.scalars(select(CanonicalProduct)).all()}
    cities = {c.id: c for c in db.scalars(select(City)).all()}
    docs = {d.id: d for d in db.scalars(select(SourceDocument)).all()}
    sources = {s.id: s for s in db.scalars(select(DataSource)).all()}
    return [_serialize_observation(r, products, cities, docs, sources) for r in rows]


@router.get("/prices/latest", response_model=list[LatestCommodityPriceOut])
def get_latest_prices(
    city_id: str | None = Query(default=None, max_length=64),
    category_id: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
) -> list[LatestCommodityPriceOut]:
    """Return latest authentic PBS MIN/AVG/MAX prices grouped by (city, commodity, spec)."""
    stmt = select(PriceObservation).where(
        PriceObservation.is_demo.is_(False),
        PriceObservation.optional_household_id.is_(None),
        PriceObservation.price_kind.in_(["PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM"]),
    )
    if city_id:
        stmt = stmt.where(PriceObservation.city_id == city_id)

    rows = db.scalars(
        stmt.order_by(PriceObservation.observation_date.desc())
    ).all()
    if not rows:
        return []

    products = {p.id: p for p in db.scalars(select(CanonicalProduct)).all()}
    cities = {c.id: c for c in db.scalars(select(City)).all()}
    docs = {d.id: d for d in db.scalars(select(SourceDocument)).all()}
    sources = {s.id: s for s in db.scalars(select(DataSource)).all()}

    # Group by (city_id, canonical_product_id, source_reference) at the latest observation_date for that group
    latest_date_by_key: dict[tuple[str, str, str], date] = {}
    grouped: dict[tuple[str, str, str], dict[str, PriceObservation]] = {}

    for r in rows:
        prod = products.get(r.canonical_product_id)
        if category_id and prod and prod.category_id != category_id:
            continue
        if q and q.strip():
            needle = q.strip().lower()
            hay = f"{prod.canonical_name if prod else ''} {r.source_reference or ''}".lower()
            if needle not in hay:
                continue

        # Key by item spec (strip filename prefix before '#') so 1kg vs 2.5kg ghee stay distinct
        spec_key = (r.source_reference or "").split("|", 1)[-1].strip() or r.canonical_product_id
        gkey = (r.city_id, r.canonical_product_id, spec_key)
        prev_dt = latest_date_by_key.get(gkey)
        if prev_dt is None:
            latest_date_by_key[gkey] = r.observation_date
            grouped[gkey] = {r.price_kind: r}
        elif r.observation_date == prev_dt:
            grouped[gkey][r.price_kind] = r

    results: list[LatestCommodityPriceOut] = []
    for gkey, kinds in grouped.items():
        ref = kinds.get("PBS_AVERAGE") or next(iter(kinds.values()))
        prod = products.get(ref.canonical_product_id)
        city = cities.get(ref.city_id)
        doc = docs.get(ref.source_document_id) if ref.source_document_id else None
        src = sources.get(ref.data_source_id)
        freshness = evaluate_freshness(
            ref.observation_date,
            freshness_policy=src.freshness_policy if src else "weekly",
            verification_status=ref.verification_status,
        )
        avg_obs = kinds.get("PBS_AVERAGE")
        min_obs = kinds.get("PBS_MINIMUM")
        max_obs = kinds.get("PBS_MAXIMUM")
        results.append(
            LatestCommodityPriceOut(
                canonical_product_id=ref.canonical_product_id,
                product_name=prod.canonical_name if prod else ref.canonical_product_id,
                category_id=prod.category_id if prod else "other",
                city_id=ref.city_id,
                city_name=city.canonical_name if city else ref.city_id,
                original_package_quantity=str(ref.original_package_quantity),
                original_package_unit=ref.original_package_unit,
                normalized_unit=ref.normalized_unit,
                min_pkr=minor_to_pkr_str(min_obs.amount_minor) if min_obs else None,
                avg_pkr=minor_to_pkr_str(avg_obs.amount_minor) if avg_obs else None,
                max_pkr=minor_to_pkr_str(max_obs.amount_minor) if max_obs else None,
                normalized_avg_unit_price=str(avg_obs.normalized_unit_price) if avg_obs else None,
                observation_date=ref.observation_date,
                publication_date=doc.publication_date if doc else None,
                source_url=doc.document_url if doc else None,
                source_reference=ref.source_reference,
                verification_status=ref.verification_status,
                freshness_status=freshness,
            )
        )

    results.sort(key=lambda x: (x.product_name, x.city_name))
    return results


@router.get("/prices/history", response_model=list[PriceHistoryPointOut])
def get_price_history(
    city_id: str = Query(..., max_length=64),
    product_id: str = Query(..., max_length=64),
    price_kind: str = Query(default="PBS_AVERAGE", max_length=32),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PriceHistoryPointOut]:
    stmt = select(PriceObservation).where(
        PriceObservation.is_demo.is_(False),
        PriceObservation.optional_household_id.is_(None),
        PriceObservation.city_id == city_id,
        PriceObservation.canonical_product_id == product_id,
        PriceObservation.price_kind == price_kind,
    )
    if start_date:
        stmt = stmt.where(PriceObservation.observation_date >= start_date)
    if end_date:
        stmt = stmt.where(PriceObservation.observation_date <= end_date)

    rows = db.scalars(stmt.order_by(PriceObservation.observation_date.asc())).all()
    prod = db.get(CanonicalProduct, product_id)
    docs = {d.id: d for d in db.scalars(select(SourceDocument)).all()}

    return [
        PriceHistoryPointOut(
            observation_date=r.observation_date,
            canonical_product_id=r.canonical_product_id,
            product_name=prod.canonical_name if prod else r.canonical_product_id,
            city_id=r.city_id,
            price_kind=r.price_kind,
            amount_minor=r.amount_minor,
            amount_pkr=minor_to_pkr_str(r.amount_minor),
            normalized_unit_price=str(r.normalized_unit_price),
            normalized_unit=r.normalized_unit,
            source_url=docs[r.source_document_id].document_url if r.source_document_id in docs else None,
        )
        for r in rows
    ]


@router.get("/prices/changes", response_model=list[PriceChangeOut])
def get_price_changes(
    city_id: str | None = Query(default=None, max_length=64),
    product_id: str | None = Query(default=None, max_length=64),
    price_kind: str = Query(default="PBS_AVERAGE", max_length=32),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[PriceChangeOut]:
    records = compute_price_changes(
        db,
        city_id=city_id,
        canonical_product_id=product_id,
        price_kind=price_kind,
        limit=limit,
    )
    return [
        PriceChangeOut(
            canonical_product_id=c.canonical_product_id,
            city_id=c.city_id,
            price_kind=c.price_kind,
            normalized_unit=c.normalized_unit,
            previous_price_pkr=minor_to_pkr_str(c.previous_price_minor) if c.previous_price_minor is not None else None,
            new_price_pkr=minor_to_pkr_str(c.new_price_minor),
            absolute_change_pkr=minor_to_pkr_str(c.absolute_change_minor) if c.absolute_change_minor is not None else None,
            percentage_change=c.percentage_change,
            previous_date=c.previous_date,
            new_date=c.new_date,
            is_first_observation=c.is_first_observation,
        )
        for c in records
    ]


@router.get("/prices/notified", response_model=list[NotifiedRuleOut])
def list_notified_prices(
    district: str | None = Query(default=None, max_length=80),
    product_id: str | None = Query(default=None, max_length=64),
    db: Session = Depends(get_db),
) -> list[NotifiedRuleOut]:
    stmt = select(NotifiedPriceRule).where(
        NotifiedPriceRule.verification_status == "verified_official"
    )
    if district:
        stmt = stmt.where(NotifiedPriceRule.district.ilike(district.strip()))
    if product_id:
        stmt = stmt.where(NotifiedPriceRule.canonical_product_id == product_id)
    rows = db.scalars(stmt.order_by(NotifiedPriceRule.effective_start.desc())).all()
    return [
        NotifiedRuleOut(
            id=r.id,
            canonical_product_id=r.canonical_product_id,
            district=r.district,
            province=r.province,
            applicable_product_grade=r.applicable_product_grade,
            applicable_specification=r.applicable_specification,
            maximum_price_minor=r.maximum_price_minor,
            maximum_price_pkr=minor_to_pkr_str(r.maximum_price_minor),
            package_quantity=str(r.package_quantity),
            package_unit=r.package_unit,
            effective_start=r.effective_start,
            effective_end=r.effective_end,
            verification_status=r.verification_status,
        )
        for r in rows
    ]


@router.get("/data-sources/{source_id}")
def get_data_source_detail(source_id: str, db: Session = Depends(get_db)) -> dict:
    src = db.get(DataSource, source_id)
    if not src:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Data source '{source_id}' not found.",
        )
    return {
        "id": src.id,
        "source_name": src.source_name,
        "source_type": src.source_type,
        "official_url": src.official_url,
        "access_method": src.access_method,
        "verification_status": src.verification_status,
        "access_policy_notes": src.access_policy_notes,
        "freshness_policy": src.freshness_policy,
    }


@router.get("/data-sources/{source_id}/documents", response_model=list[SourceDocumentOut])
def list_source_documents(
    source_id: str,
    db: Session = Depends(get_db),
) -> list[SourceDocumentOut]:
    if not db.get(DataSource, source_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Data source '{source_id}' not found.",
        )
    docs = db.scalars(
        select(SourceDocument)
        .where(SourceDocument.data_source_id == source_id)
        .order_by(SourceDocument.publication_date.desc())
    ).all()
    return [
        SourceDocumentOut(
            id=d.id,
            data_source_id=d.data_source_id,
            document_url=d.document_url,
            document_title=d.document_title,
            publication_date=d.publication_date,
            file_type=d.file_type,
            parser_version=d.parser_version,
            verification_status=d.verification_status,
        )
        for d in docs
    ]
