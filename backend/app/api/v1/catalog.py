"""Public read-only catalog, price provenance, and utility endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import (
    CanonicalProduct,
    City,
    ProductAlias,
    ProductCategory,
)
from app.models.pricing import DataSource, NotifiedPriceRule, PriceObservation
from app.schemas.phase3 import (
    CategoryOut,
    CityOut,
    DataSourceOut,
    DataStatusOut,
    MatchRequest,
    MatchResponse,
    NormalizeRequest,
    NormalizeResponse,
    ProductAliasOut,
    ProductOut,
    UnitConvertRequest,
    UnitConvertResponse,
)
from app.security.session import get_db
from app.services.freshness_service import evaluate_freshness
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import FinancialValidationError

router = APIRouter(tags=["catalog"])
_converter = UnitConverter()
_normalizer = ProductNormalizer(_converter)
_matcher = ProductMatcher(_normalizer)


@router.get("/cities", response_model=list[CityOut])
def list_cities(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[CityOut]:
    rows = db.scalars(
        select(City)
        .where(City.is_active.is_(True))
        .order_by(City.canonical_name)
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        CityOut(
            id=r.id,
            canonical_name=r.canonical_name,
            name_urdu=r.name_urdu,
            province=r.province,
            country=r.country,
            timezone=r.timezone,
            pbs_city_code=r.pbs_city_code,
            verification_status=r.verification_status,
        )
        for r in rows
    ]


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)) -> list[CategoryOut]:
    rows = db.scalars(
        select(ProductCategory)
        .where(ProductCategory.is_active.is_(True))
        .order_by(ProductCategory.canonical_name)
    ).all()
    return [
        CategoryOut(
            id=r.id,
            canonical_name=r.canonical_name,
            name_urdu=r.name_urdu,
            parent_category_id=r.parent_category_id,
        )
        for r in rows
    ]


@router.get("/products", response_model=list[ProductOut])
def list_products(
    q: str | None = Query(default=None, max_length=120),
    category_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ProductOut]:
    stmt = select(CanonicalProduct).where(CanonicalProduct.is_active.is_(True))
    if category_id:
        stmt = stmt.where(CanonicalProduct.category_id == category_id)
    if q and q.strip():
        needle = f"%{q.strip().lower()}%"
        alias_ids = db.scalars(
            select(ProductAlias.canonical_product_id).where(
                ProductAlias.normalized_alias.like(needle)
            )
        ).all()
        stmt = stmt.where(
            func.lower(CanonicalProduct.canonical_name).like(needle)
            | CanonicalProduct.id.in_(alias_ids)
        )
    rows = db.scalars(
        stmt.order_by(CanonicalProduct.canonical_name).offset(offset).limit(limit)
    ).all()

    result: list[ProductOut] = []
    for p in rows:
        aliases = db.scalars(
            select(ProductAlias).where(ProductAlias.canonical_product_id == p.id)
        ).all()
        result.append(
            ProductOut(
                id=p.id,
                category_id=p.category_id,
                canonical_name=p.canonical_name,
                name_urdu=p.name_urdu,
                product_type=p.product_type,
                specification=p.specification,
                grade=p.grade,
                base_unit=p.base_unit,
                verification_status=p.verification_status,
                aliases=[
                    ProductAliasOut(
                        alias=a.alias,
                        language=a.language,
                        verification_status=a.verification_status,
                    )
                    for a in aliases
                ],
            )
        )
    return result


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: str, db: Session = Depends(get_db)) -> ProductOut:
    p = db.get(CanonicalProduct, product_id)
    if not p:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product '{product_id}' not found.",
        )
    aliases = db.scalars(
        select(ProductAlias).where(ProductAlias.canonical_product_id == p.id)
    ).all()
    return ProductOut(
        id=p.id,
        category_id=p.category_id,
        canonical_name=p.canonical_name,
        name_urdu=p.name_urdu,
        product_type=p.product_type,
        specification=p.specification,
        grade=p.grade,
        base_unit=p.base_unit,
        verification_status=p.verification_status,
        aliases=[
            ProductAliasOut(
                alias=a.alias,
                language=a.language,
                verification_status=a.verification_status,
            )
            for a in aliases
        ],
    )


@router.get("/data-sources", response_model=list[DataSourceOut])
def list_data_sources(db: Session = Depends(get_db)) -> list[DataSourceOut]:
    rows = db.scalars(select(DataSource).order_by(DataSource.source_name)).all()
    return [
        DataSourceOut(
            id=r.id,
            source_name=r.source_name,
            source_type=r.source_type,
            official_url=r.official_url,
            access_method=r.access_method,
            verification_status=r.verification_status,
            freshness_policy=r.freshness_policy,
        )
        for r in rows
    ]


@router.get("/data-status", response_model=DataStatusOut)
def get_data_status(db: Session = Depends(get_db)) -> DataStatusOut:
    cities_count = db.scalar(select(func.count()).select_from(City)) or 0
    verified_pbs_cities = (
        db.scalar(
            select(func.count())
            .select_from(City)
            .where(City.verification_status == "verified_pbs")
        )
        or 0
    )
    categories_count = db.scalar(select(func.count()).select_from(ProductCategory)) or 0
    products_count = db.scalar(select(func.count()).select_from(CanonicalProduct)) or 0
    aliases_count = db.scalar(select(func.count()).select_from(ProductAlias)) or 0
    official_obs = (
        db.scalar(
            select(func.count())
            .select_from(PriceObservation)
            .where(
                PriceObservation.is_demo.is_(False),
                PriceObservation.price_kind.in_(
                    ["PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM", "NOTIFIED_MAXIMUM"]
                ),
            )
        )
        or 0
    )
    mapped_commodities = (
        db.scalar(
            select(func.count(func.distinct(PriceObservation.canonical_product_id))).where(
                PriceObservation.is_demo.is_(False),
                PriceObservation.data_source_id == "pbs_spi",
            )
        )
        or 0
    )
    latest_obs_date = db.scalar(
        select(func.max(PriceObservation.observation_date)).where(
            PriceObservation.is_demo.is_(False),
            PriceObservation.data_source_id == "pbs_spi",
        )
    )
    retailer_obs = (
        db.scalar(
            select(func.count())
            .select_from(PriceObservation)
            .where(
                PriceObservation.is_demo.is_(False),
                PriceObservation.price_kind == "RETAILER_ADVERTISED",
            )
        )
        or 0
    )
    notified_rules = (
        db.scalar(
            select(func.count())
            .select_from(NotifiedPriceRule)
            .where(NotifiedPriceRule.verification_status == "verified_official")
        )
        or 0
    )
    freshness = evaluate_freshness(
        latest_obs_date,
        freshness_policy="weekly",
        verification_status="verified_official" if official_obs > 0 else "official_pending_phase4",
    )
    return DataStatusOut(
        cities_count=cities_count,
        verified_pbs_cities_count=verified_pbs_cities,
        categories_count=categories_count,
        products_count=products_count,
        mapped_commodities_count=mapped_commodities,
        aliases_count=aliases_count,
        official_price_observations_count=official_obs,
        retailer_price_observations_count=retailer_obs,
        notified_rules_count=notified_rules,
        latest_observation_date=latest_obs_date,
        freshness_status=freshness,
        official_feeds_status="active" if official_obs > 0 else "pending_phase4",
        notified_feeds_status="active" if notified_rules > 0 else "blocked_no_verified_public_source",
        retailer_feeds_status="active" if retailer_obs > 0 else "pending_phase5",
    )


@router.post("/products/normalize", response_model=NormalizeResponse)
def normalize_product(payload: NormalizeRequest) -> NormalizeResponse:
    res = _normalizer.normalize(payload.text)
    return NormalizeResponse(
        original_text=res.original_text,
        normalized_text=res.normalized_text,
        product_query=res.product_query,
        extracted_quantity=str(res.extracted_quantity) if res.extracted_quantity is not None else None,
        extracted_unit=res.extracted_unit,
        normalized_quantity=str(res.normalized_quantity) if res.normalized_quantity is not None else None,
        normalized_unit=res.normalized_unit,
        package_count=res.package_count,
        dimension=res.dimension,
    )


@router.post("/products/match", response_model=MatchResponse)
def match_product(
    payload: MatchRequest,
    db: Session = Depends(get_db),
) -> MatchResponse:
    res = _matcher.match(
        db,
        payload.text,
        barcode=payload.barcode,
        brand_name=payload.brand_name,
        expected_unit=payload.expected_unit,
    )
    return MatchResponse(
        original_input=res.original_input,
        normalized_input=res.normalized_input,
        candidate_product_ids=res.candidate_product_ids,
        matched_variant_id=res.matched_variant_id,
        match_classification=res.match_classification,
        similarity_score=res.similarity_score,
        matching_evidence=res.matching_evidence,
        conflicting_attributes=res.conflicting_attributes,
        missing_attributes=res.missing_attributes,
        requires_confirmation=res.requires_confirmation,
    )


@router.post("/units/convert", response_model=UnitConvertResponse)
def convert_units(payload: UnitConvertRequest) -> UnitConvertResponse:
    try:
        if payload.multipack_expression:
            res = _converter.parse_multipack(payload.multipack_expression)
        elif payload.quantity is not None and payload.from_unit:
            if payload.to_unit:
                res = _converter.convert(payload.quantity, payload.from_unit, payload.to_unit)
            else:
                res = _converter.to_canonical(payload.quantity, payload.from_unit)
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provide either multipack_expression or quantity + from_unit.",
            )
    except (UnitConversionError, FinancialValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return UnitConvertResponse(
        original_quantity=str(res.original_quantity),
        original_unit=res.original_unit,
        normalized_quantity=str(res.normalized_quantity),
        normalized_unit=res.normalized_unit,
        dimension=res.dimension,
        package_count=res.package_count,
    )
