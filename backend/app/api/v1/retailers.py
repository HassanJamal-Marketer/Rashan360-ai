"""Phase 5 public retailer directory, retail products, advertised prices, history, changes, and status endpoints."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ingestion.retailers.base import evaluate_promotional_offer
from app.models.catalog import CanonicalProduct, City, Retailer, Store
from app.models.pricing import DataSource, IngestionRun, PriceObservation, SourceDocument
from app.security.session import get_db
from app.services.freshness_service import evaluate_freshness
from app.utils.finance import minor_to_pkr_str

router = APIRouter(tags=["retailers"])


class RetailerOut(BaseModel):
    id: str
    name: str
    retailer_type: str
    website_url: str | None = None
    access_policy_status: str
    verification_status: str
    store_count: int = 0
    observation_count: int = 0


class StoreOut(BaseModel):
    id: str
    retailer_id: str
    retailer_name: str
    city_id: str
    city_name: str
    branch_name: str
    public_address: str | None = None
    delivery_coverage: str | None = None
    official_branch_reference: str | None = None
    delivery_fee_minor: int | None = None
    minimum_order_minor: int | None = None
    free_delivery_threshold_minor: int | None = None
    location_verification_status: str
    last_verified_at: datetime | None = None


class RetailPriceOut(BaseModel):
    id: str
    retailer_id: str | None = None
    retailer_name: str
    store_id: str | None = None
    store_name: str | None = None
    retailer_product_id: str | None = None
    original_product_name: str
    canonical_product_id: str
    canonical_product_name: str
    category_id: str
    brand_name: str | None = None
    city_id: str
    city_name: str
    location_scope: str
    price_kind: str
    amount_minor: int
    amount_pkr: str
    regular_amount_minor: int | None = None
    regular_amount_pkr: str | None = None
    promo_amount_minor: int | None = None
    promo_amount_pkr: str | None = None
    currency: str
    original_package_quantity: str
    original_package_unit: str
    package_count: int
    normalized_quantity: str
    normalized_unit: str
    normalized_unit_price: str
    availability_status: str
    observation_date: date
    validity_start: date | None = None
    validity_end: date | None = None
    offer_conditions: str | None = None
    is_promotional: bool
    is_offer_active: bool
    is_offer_expired: bool
    is_offer_conditional: bool
    discount_percentage: str | None = None
    eligibility_note: str
    product_url: str | None = None
    source_reference: str | None = None
    verification_status: str
    freshness_status: str
    delivery_fee_minor: int | None = None
    free_delivery_threshold_minor: int | None = None


class RetailStatusOut(BaseModel):
    connected_retailers: int
    total_directory_retailers: int
    verified_stores: int
    total_retail_observations: int
    covered_cities: list[str]
    latest_observation_date: date | None = None
    last_successful_import_at: datetime | None = None
    last_run_status: str | None = None
    freshness_status: str


def _obs_to_retail_out(
    obs: PriceObservation,
    prod: CanonicalProduct,
    city: City,
    store: Store | None,
    retailer: Retailer | None,
) -> RetailPriceOut:
    offer = evaluate_promotional_offer(
        advertised_minor=obs.amount_minor,
        regular_minor=obs.regular_amount_minor,
        promo_minor=obs.promo_amount_minor,
        offer_start=obs.validity_start,
        offer_end=obs.validity_end,
        minimum_quantity=obs.minimum_quantity,
        is_membership_only=obs.is_membership_only,
        is_coupon_dependent=obs.is_coupon_dependent,
        offer_conditions=obs.offer_conditions,
    )
    fresh = evaluate_freshness(obs.observation_date)
    return RetailPriceOut(
        id=obs.id,
        retailer_id=retailer.id if retailer else None,
        retailer_name=retailer.name if retailer else obs.data_source_id,
        store_id=store.id if store else None,
        store_name=store.branch_name if store else None,
        retailer_product_id=obs.retailer_product_id,
        original_product_name=obs.original_product_name or prod.canonical_name,
        canonical_product_id=obs.canonical_product_id,
        canonical_product_name=prod.canonical_name,
        category_id=prod.category_id,
        brand_name=obs.brand_name,
        city_id=obs.city_id,
        city_name=city.canonical_name,
        location_scope=obs.location_scope,
        price_kind=obs.price_kind,
        amount_minor=obs.amount_minor,
        amount_pkr=minor_to_pkr_str(obs.amount_minor),
        regular_amount_minor=obs.regular_amount_minor,
        regular_amount_pkr=minor_to_pkr_str(obs.regular_amount_minor) if obs.regular_amount_minor is not None else None,
        promo_amount_minor=obs.promo_amount_minor,
        promo_amount_pkr=minor_to_pkr_str(obs.promo_amount_minor) if obs.promo_amount_minor is not None else None,
        currency=obs.currency,
        original_package_quantity=str(obs.original_package_quantity.normalize()),
        original_package_unit=obs.original_package_unit,
        package_count=obs.package_count,
        normalized_quantity=str(obs.normalized_quantity.normalize()),
        normalized_unit=obs.normalized_unit,
        normalized_unit_price=f"{obs.normalized_unit_price:.4f}",
        availability_status=obs.availability_status,
        observation_date=obs.observation_date,
        validity_start=obs.validity_start,
        validity_end=obs.validity_end,
        offer_conditions=obs.offer_conditions,
        is_promotional=offer.is_promotional,
        is_offer_active=offer.is_currently_active,
        is_offer_expired=offer.is_expired,
        is_offer_conditional=offer.is_conditional,
        discount_percentage=str(offer.discount_percentage) if offer.discount_percentage is not None else None,
        eligibility_note=offer.eligibility_note,
        product_url=obs.product_url,
        source_reference=obs.source_reference,
        verification_status=obs.verification_status,
        freshness_status=fresh,
        delivery_fee_minor=store.delivery_fee_minor if store else None,
        free_delivery_threshold_minor=store.free_delivery_threshold_minor if store else None,
    )


@router.get("/retailers", response_model=list[RetailerOut])
def list_retailers(
    city_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[RetailerOut]:
    retailers = list(db.scalars(select(Retailer).order_by(Retailer.name)))
    out: list[RetailerOut] = []
    for r in retailers:
        s_q = select(func.count(Store.id)).where(Store.retailer_id == r.id)
        if city_id:
            s_q = s_q.where(Store.city_id == city_id)
        s_count = int(db.scalar(s_q) or 0)
        if city_id and s_count == 0:
            continue
        obs_q = (
            select(func.count(PriceObservation.id))
            .join(Store, PriceObservation.optional_store_id == Store.id)
            .where(
                Store.retailer_id == r.id,
                PriceObservation.price_kind == "RETAILER_ADVERTISED",
                PriceObservation.is_demo.is_(False),
                PriceObservation.optional_household_id.is_(None),
            )
        )
        if city_id:
            obs_q = obs_q.where(PriceObservation.city_id == city_id)
        o_count = int(db.scalar(obs_q) or 0)
        out.append(
            RetailerOut(
                id=r.id,
                name=r.name,
                retailer_type=r.retailer_type,
                website_url=r.website_url,
                access_policy_status=r.access_policy_status,
                verification_status=r.verification_status,
                store_count=s_count,
                observation_count=o_count,
            )
        )
    return out


@router.get("/retailers/{retailer_id}", response_model=RetailerOut)
def get_retailer(retailer_id: str, db: Session = Depends(get_db)) -> RetailerOut:
    r = db.get(Retailer, retailer_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retailer not found.")
    s_count = int(db.scalar(select(func.count(Store.id)).where(Store.retailer_id == r.id)) or 0)
    o_count = int(
        db.scalar(
            select(func.count(PriceObservation.id))
            .join(Store, PriceObservation.optional_store_id == Store.id)
            .where(
                Store.retailer_id == r.id,
                PriceObservation.price_kind == "RETAILER_ADVERTISED",
                PriceObservation.is_demo.is_(False),
                PriceObservation.optional_household_id.is_(None),
            )
        )
        or 0
    )
    return RetailerOut(
        id=r.id,
        name=r.name,
        retailer_type=r.retailer_type,
        website_url=r.website_url,
        access_policy_status=r.access_policy_status,
        verification_status=r.verification_status,
        store_count=s_count,
        observation_count=o_count,
    )


@router.get("/retailers/{retailer_id}/stores", response_model=list[StoreOut])
def list_retailer_stores(
    retailer_id: str,
    city_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[StoreOut]:
    r = db.get(Retailer, retailer_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retailer not found.")
    stmt = (
        select(Store, City)
        .join(City, Store.city_id == City.id)
        .where(Store.retailer_id == retailer_id)
        .order_by(City.canonical_name, Store.branch_name)
    )
    if city_id:
        stmt = stmt.where(Store.city_id == city_id)
    rows = db.execute(stmt).all()
    return [
        StoreOut(
            id=s.id,
            retailer_id=r.id,
            retailer_name=r.name,
            city_id=c.id,
            city_name=c.canonical_name,
            branch_name=s.branch_name,
            public_address=s.public_address,
            delivery_coverage=s.delivery_coverage,
            official_branch_reference=s.official_branch_reference,
            delivery_fee_minor=s.delivery_fee_minor,
            minimum_order_minor=s.minimum_order_minor,
            free_delivery_threshold_minor=s.free_delivery_threshold_minor,
            location_verification_status=s.location_verification_status,
            last_verified_at=s.last_verified_at,
        )
        for s, c in rows
    ]


@router.get("/stores", response_model=list[StoreOut])
def list_stores(
    city_id: str | None = Query(default=None),
    retailer_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[StoreOut]:
    stmt = (
        select(Store, Retailer, City)
        .join(Retailer, Store.retailer_id == Retailer.id)
        .join(City, Store.city_id == City.id)
        .order_by(City.canonical_name, Retailer.name, Store.branch_name)
    )
    if city_id:
        stmt = stmt.where(Store.city_id == city_id)
    if retailer_id:
        stmt = stmt.where(Store.retailer_id == retailer_id)
    rows = db.execute(stmt).all()
    return [
        StoreOut(
            id=s.id,
            retailer_id=r.id,
            retailer_name=r.name,
            city_id=c.id,
            city_name=c.canonical_name,
            branch_name=s.branch_name,
            public_address=s.public_address,
            delivery_coverage=s.delivery_coverage,
            official_branch_reference=s.official_branch_reference,
            delivery_fee_minor=s.delivery_fee_minor,
            minimum_order_minor=s.minimum_order_minor,
            free_delivery_threshold_minor=s.free_delivery_threshold_minor,
            location_verification_status=s.location_verification_status,
            last_verified_at=s.last_verified_at,
        )
        for s, r, c in rows
    ]


@router.get("/retail-prices", response_model=list[RetailPriceOut])
def list_retail_prices(
    city_id: str | None = Query(default=None),
    retailer_id: str | None = Query(default=None),
    store_id: str | None = Query(default=None),
    product_id: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    search: str | None = Query(default=None),
    package_size: str | None = Query(default=None),
    location_scope: str | None = Query(default=None),
    availability: str | None = Query(default=None),
    observation_date: date | None = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[RetailPriceOut]:
    """Return strictly public RETAILER_ADVERTISED prices (never exposes private household quotations or demo data)."""
    stmt = (
        select(PriceObservation, CanonicalProduct, City, Store, Retailer)
        .join(CanonicalProduct, PriceObservation.canonical_product_id == CanonicalProduct.id)
        .join(City, PriceObservation.city_id == City.id)
        .outerjoin(Store, PriceObservation.optional_store_id == Store.id)
        .outerjoin(Retailer, Store.retailer_id == Retailer.id)
        .where(
            PriceObservation.price_kind == "RETAILER_ADVERTISED",
            PriceObservation.is_demo.is_(False),
            PriceObservation.optional_household_id.is_(None),
        )
        .order_by(PriceObservation.observation_date.desc(), PriceObservation.original_product_name)
    )
    if city_id:
        stmt = stmt.where(PriceObservation.city_id == city_id)
    if retailer_id:
        stmt = stmt.where(Store.retailer_id == retailer_id)
    if store_id:
        stmt = stmt.where(PriceObservation.optional_store_id == store_id)
    if product_id:
        stmt = stmt.where(PriceObservation.canonical_product_id == product_id)
    if category_id:
        stmt = stmt.where(CanonicalProduct.category_id == category_id)
    if brand:
        stmt = stmt.where(PriceObservation.brand_name.ilike(f"%{brand.strip()}%"))
    if search:
        s = f"%{search.strip()}%"
        stmt = stmt.where(
            PriceObservation.original_product_name.ilike(s)
            | CanonicalProduct.canonical_name.ilike(s)
        )
    if location_scope:
        stmt = stmt.where(PriceObservation.location_scope == location_scope)
    if availability:
        stmt = stmt.where(PriceObservation.availability_status == availability.lower())
    if observation_date:
        stmt = stmt.where(PriceObservation.observation_date == observation_date)

    rows = db.execute(stmt.offset(offset).limit(limit)).all()
    out: list[RetailPriceOut] = []
    for obs, prod, city, store, retailer in rows:
        item = _obs_to_retail_out(obs, prod, city, store, retailer)
        if package_size:
            pkg_str = f"{item.original_package_quantity}{item.original_package_unit}".lower()
            if package_size.strip().lower().replace(" ", "") not in pkg_str.replace(" ", ""):
                continue
        if active_only and item.is_offer_expired:
            continue
        out.append(item)
    return out


@router.get("/retail-products", response_model=list[RetailPriceOut])
def list_retail_products(
    city_id: str | None = Query(default=None),
    retailer_id: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    search: str | None = Query(default=None),
    location_scope: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[RetailPriceOut]:
    """Latest retail product snapshot per (data_source, city, retailer_product_id)."""
    all_rows = list_retail_prices(
        city_id=city_id,
        retailer_id=retailer_id,
        store_id=None,
        product_id=None,
        category_id=category_id,
        brand=brand,
        search=search,
        package_size=None,
        location_scope=location_scope,
        availability=None,
        observation_date=None,
        active_only=False,
        limit=limit * 2,
        offset=0,
        db=db,
    )
    seen: set[tuple[str | None, str, str | None]] = set()
    latest: list[RetailPriceOut] = []
    for item in all_rows:
        key = (item.retailer_id, item.city_id, item.retailer_product_id or item.id)
        if key in seen:
            continue
        seen.add(key)
        latest.append(item)
        if len(latest) >= limit:
            break
    return latest


@router.get("/retail-products/{observation_id}", response_model=RetailPriceOut)
def get_retail_product(observation_id: str, db: Session = Depends(get_db)) -> RetailPriceOut:
    row = db.execute(
        select(PriceObservation, CanonicalProduct, City, Store, Retailer)
        .join(CanonicalProduct, PriceObservation.canonical_product_id == CanonicalProduct.id)
        .join(City, PriceObservation.city_id == City.id)
        .outerjoin(Store, PriceObservation.optional_store_id == Store.id)
        .outerjoin(Retailer, Store.retailer_id == Retailer.id)
        .where(
            PriceObservation.id == observation_id,
            PriceObservation.price_kind == "RETAILER_ADVERTISED",
            PriceObservation.is_demo.is_(False),
            PriceObservation.optional_household_id.is_(None),
        )
    ).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retail product not found.")
    return _obs_to_retail_out(*row)


@router.get("/retail-prices/history", response_model=list[RetailPriceOut])
def retail_price_history(
    retailer_product_id: str | None = Query(default=None),
    product_id: str | None = Query(default=None),
    city_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[RetailPriceOut]:
    stmt = (
        select(PriceObservation, CanonicalProduct, City, Store, Retailer)
        .join(CanonicalProduct, PriceObservation.canonical_product_id == CanonicalProduct.id)
        .join(City, PriceObservation.city_id == City.id)
        .outerjoin(Store, PriceObservation.optional_store_id == Store.id)
        .outerjoin(Retailer, Store.retailer_id == Retailer.id)
        .where(
            PriceObservation.price_kind == "RETAILER_ADVERTISED",
            PriceObservation.is_demo.is_(False),
            PriceObservation.optional_household_id.is_(None),
        )
        .order_by(PriceObservation.observation_date.asc())
    )
    if retailer_product_id:
        stmt = stmt.where(PriceObservation.retailer_product_id == retailer_product_id)
    if product_id:
        stmt = stmt.where(PriceObservation.canonical_product_id == product_id)
    if city_id:
        stmt = stmt.where(PriceObservation.city_id == city_id)
    return [_obs_to_retail_out(*r) for r in db.execute(stmt.limit(200)).all()]


@router.get("/retail-prices/changes")
def retail_price_changes(
    city_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Compute genuine comparable retail price changes across snapshots (same SKU, city, scope, eligibility)."""
    stmt = (
        select(PriceObservation)
        .where(
            PriceObservation.price_kind == "RETAILER_ADVERTISED",
            PriceObservation.is_demo.is_(False),
            PriceObservation.optional_household_id.is_(None),
        )
        .order_by(PriceObservation.observation_date.asc())
    )
    if city_id:
        stmt = stmt.where(PriceObservation.city_id == city_id)
    rows = list(db.scalars(stmt))
    grouped: dict[tuple, list[PriceObservation]] = {}
    for obs in rows:
        key = (
            obs.data_source_id,
            obs.city_id,
            obs.location_scope,
            obs.retailer_product_id or obs.id,
            obs.is_membership_only,
            obs.is_coupon_dependent,
        )
        grouped.setdefault(key, []).append(obs)

    changes: list[dict] = []
    for series in grouped.values():
        if len(series) < 2:
            continue
        prev, curr = series[-2], series[-1]
        if prev.amount_minor == curr.amount_minor:
            continue
        diff = curr.amount_minor - prev.amount_minor
        pct = ((Decimal(diff) * Decimal("100")) / Decimal(prev.amount_minor)).quantize(Decimal("0.01"))
        changes.append(
            {
                "retailer_product_id": curr.retailer_product_id,
                "original_product_name": curr.original_product_name,
                "canonical_product_id": curr.canonical_product_id,
                "city_id": curr.city_id,
                "location_scope": curr.location_scope,
                "previous_price_pkr": minor_to_pkr_str(prev.amount_minor),
                "new_price_pkr": minor_to_pkr_str(curr.amount_minor),
                "absolute_change_pkr": minor_to_pkr_str(diff),
                "percentage_change": str(pct),
                "previous_date": prev.observation_date.isoformat(),
                "new_date": curr.observation_date.isoformat(),
                "previous_source_document_id": prev.source_document_id,
                "new_source_document_id": curr.source_document_id,
            }
        )
    return changes


@router.get("/retailer-status", response_model=RetailStatusOut)
def get_retailer_status(db: Session = Depends(get_db)) -> RetailStatusOut:
    total_dir = int(db.scalar(select(func.count(Retailer.id))) or 0)
    verified_stores = int(
        db.scalar(
            select(func.count(Store.id)).where(
                Store.location_verification_status.in_(
                    ["physical_branch_verified", "online_delivery_verified"]
                )
            )
        )
        or 0
    )
    total_obs = int(
        db.scalar(
            select(func.count(PriceObservation.id)).where(
                PriceObservation.price_kind == "RETAILER_ADVERTISED",
                PriceObservation.is_demo.is_(False),
                PriceObservation.optional_household_id.is_(None),
            )
        )
        or 0
    )
    covered_cities = list(
        db.scalars(
            select(PriceObservation.city_id)
            .where(
                PriceObservation.price_kind == "RETAILER_ADVERTISED",
                PriceObservation.is_demo.is_(False),
                PriceObservation.optional_household_id.is_(None),
            )
            .distinct()
        )
    )
    connected_retailers = int(
        db.scalar(
            select(func.count(Store.retailer_id.distinct()))
            .join(PriceObservation, PriceObservation.optional_store_id == Store.id)
            .where(
                PriceObservation.price_kind == "RETAILER_ADVERTISED",
                PriceObservation.is_demo.is_(False),
                PriceObservation.optional_household_id.is_(None),
            )
        )
        or 0
    )
    latest_date = db.scalar(
        select(func.max(PriceObservation.observation_date)).where(
            PriceObservation.price_kind == "RETAILER_ADVERTISED",
            PriceObservation.is_demo.is_(False),
            PriceObservation.optional_household_id.is_(None),
        )
    )
    retailer_source_ids = list(
        db.scalars(
            select(DataSource.id).where(
                DataSource.source_type.in_(["retailer_catalogue", "retailer_manual"])
            )
        )
    )
    last_ok = None
    last_run_status = None
    if retailer_source_ids:
        last_ok = db.scalar(
            select(func.max(IngestionRun.completed_at)).where(
                IngestionRun.data_source_id.in_(retailer_source_ids),
                IngestionRun.status == "completed",
            )
        )
        latest_run = db.scalar(
            select(IngestionRun)
            .where(IngestionRun.data_source_id.in_(retailer_source_ids))
            .order_by(IngestionRun.started_at.desc())
            .limit(1)
        )
        last_run_status = latest_run.status if latest_run else None

    fresh = evaluate_freshness(latest_date) if latest_date else "unavailable"
    return RetailStatusOut(
        connected_retailers=connected_retailers,
        total_directory_retailers=total_dir,
        verified_stores=verified_stores,
        total_retail_observations=total_obs,
        covered_cities=covered_cities,
        latest_observation_date=latest_date,
        last_successful_import_at=last_ok,
        last_run_status=last_run_status,
        freshness_status=fresh,
    )
