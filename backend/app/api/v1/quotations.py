"""Phase 5 private session-scoped Kiryana Connect quotation management & parsing endpoints."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.base import utcnow
from app.models.catalog import CanonicalProduct, City, PrivateShopLabel
from app.models.household import ConsentRecord, Household
from app.models.operations import Quotation, QuotationItem
from app.models.pricing import DataSource, PriceObservation
from app.security.session import get_current_household, get_db
from app.services.ai.ai_error_handler import GeminiServiceError
from app.services.ai.upload_validator import ImageUploadError
from app.services.events import record_household_event
from app.services.haqcheck.receipt_service import extract_kiryana_quotation_image
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.quotation_parser import (
    KiryanaQuotationTextParser,
    compute_quotation_item_math,
    evaluate_quotation_validity,
)
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import FinancialValidationError, minor_to_pkr_str

router = APIRouter(tags=["quotations"])
_converter = UnitConverter()
_normalizer = ProductNormalizer(_converter)
_matcher = ProductMatcher(_normalizer)
_text_parser = KiryanaQuotationTextParser()


class PrivateShopCreate(BaseModel):
    shop_label: str = Field(..., min_length=1, max_length=160)
    city_id: str = Field(..., min_length=1, max_length=64)
    neighborhood: str | None = Field(default=None, max_length=160)


class PrivateShopOut(BaseModel):
    id: str
    shop_label: str
    city_id: str | None = None
    neighborhood: str | None = None


class ParseQuotationTextIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=10_000)


class ParsedCandidateOut(BaseModel):
    original_line: str
    product_name: str
    quantity: str | None = None
    unit: str | None = None
    quoted_price_pkr: str | None = None
    price_basis: str
    canonical_product_id: str | None = None
    canonical_product_name: str | None = None
    match_classification: str
    normalized_quantity: str | None = None
    normalized_unit: str | None = None
    normalized_unit_price: str | None = None
    missing_fields: list[str]
    needs_clarification: bool
    clarification_reason: str | None = None


class QuotationItemIn(BaseModel):
    original_product_name: str = Field(..., min_length=1, max_length=200)
    brand_name: str | None = Field(default=None, max_length=120)
    canonical_product_id: str | None = Field(default=None, max_length=64)
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    quoted_price_minor: int = Field(..., ge=0)
    price_basis: Literal["TOTAL_FOR_QUANTITY", "PRICE_PER_UNIT", "UNKNOWN"] = "TOTAL_FOR_QUANTITY"
    notes: str | None = Field(default=None, max_length=300)


class QuotationCreateIn(BaseModel):
    shop_label: str = Field(..., min_length=1, max_length=160)
    city_id: str = Field(..., min_length=1, max_length=64)
    neighborhood: str | None = Field(default=None, max_length=160)
    quotation_date: date
    validity_end: date | None = None
    source_type: Literal[
        "manual_entry",
        "shop_price_board",
        "handwritten_quotation",
        "whatsapp_quotation",
        "other",
    ] = "manual_entry"
    sharing_consent_status: Literal["private", "opted_in_anonymized"] = "private"
    notes: str | None = Field(default=None, max_length=500)
    items: list[QuotationItemIn] = Field(..., min_length=1, max_length=100)


class QuotationUpdateIn(BaseModel):
    shop_label: str | None = Field(default=None, min_length=1, max_length=160)
    city_id: str | None = Field(default=None, min_length=1, max_length=64)
    neighborhood: str | None = Field(default=None, max_length=160)
    quotation_date: date | None = None
    validity_end: date | None = None
    sharing_consent_status: Literal["private", "opted_in_anonymized"] | None = None
    notes: str | None = Field(default=None, max_length=500)
    items: list[QuotationItemIn] | None = Field(default=None, min_length=1, max_length=100)


class QuotationItemDetailOut(BaseModel):
    id: str
    original_product_name: str
    brand_name: str | None = None
    canonical_product_id: str | None = None
    canonical_product_name: str | None = None
    quantity: str
    unit: str
    quoted_price_minor: int
    quoted_price_pkr: str
    price_basis: str
    line_total_minor: int
    line_total_pkr: str
    normalized_quantity: str | None = None
    normalized_unit: str | None = None
    normalized_unit_price: str | None = None
    match_classification: str
    needs_clarification: bool
    clarification_reason: str | None = None
    confirmation_status: str
    notes: str | None = None


class QuotationDetailOut(BaseModel):
    id: str
    shop_label: str
    neighborhood: str | None = None
    city_id: str
    quotation_date: date
    validity_end: date | None = None
    validity_status: str
    validity_label: str
    validity_note: str
    source_type: str
    review_status: str
    sharing_consent_status: str
    confirmed_at: datetime | None = None
    total_minor: int
    total_pkr: str
    needs_clarification_count: int
    notes: str | None = None
    items: list[QuotationItemDetailOut]


class QuotationPriceOut(BaseModel):
    id: str
    canonical_product_id: str
    canonical_product_name: str
    original_product_name: str | None = None
    shop_label: str
    city_id: str
    price_kind: str
    amount_minor: int
    amount_pkr: str
    original_package_quantity: str
    original_package_unit: str
    normalized_quantity: str
    normalized_unit: str
    normalized_unit_price: str
    observation_date: date
    validity_end: date | None = None
    verification_status: str


def _get_or_create_shop(
    db: Session,
    household_id: str,
    shop_label: str,
    city_id: str,
    neighborhood: str | None,
) -> PrivateShopLabel:
    norm_label = " ".join(shop_label.strip().lower().split())
    shop = db.scalar(
        select(PrivateShopLabel).where(
            PrivateShopLabel.household_id == household_id,
            PrivateShopLabel.normalized_label == norm_label,
        )
    )
    if shop:
        if neighborhood is not None:
            shop.neighborhood = neighborhood.strip() or None
        return shop
    shop = PrivateShopLabel(
        household_id=household_id,
        city_id=city_id,
        shop_label=shop_label.strip(),
        normalized_label=norm_label,
        neighborhood=neighborhood.strip() if neighborhood else None,
    )
    db.add(shop)
    db.flush()
    return shop


def _build_quotation_item(
    db: Session,
    quotation_id: str,
    item_in: QuotationItemIn,
) -> QuotationItem:
    reasons: list[str] = []
    norm_qty: Decimal | None = None
    norm_unit: str | None = None
    norm_unit_price: Decimal | None = None

    try:
        norm_qty, norm_unit, norm_unit_price, _ = compute_quotation_item_math(
            quantity=item_in.quantity,
            unit=item_in.unit,
            quoted_price_minor=item_in.quoted_price_minor,
            price_basis=item_in.price_basis,
        )
    except (UnitConversionError, FinancialValidationError) as exc:
        reasons.append(str(exc))

    if item_in.price_basis == "UNKNOWN":
        reasons.append("Price basis is UNKNOWN; select Total for Quantity or Price per Unit.")

    # Resolve canonical product
    canonical_id = item_in.canonical_product_id
    match_cls = "USER_CONFIRMED"
    if canonical_id:
        if db.get(CanonicalProduct, canonical_id) is None:
            reasons.append(f"Unknown canonical_product_id '{canonical_id}'.")
            canonical_id = None
            match_cls = "UNMATCHED"
    else:
        match_res = _matcher.match(db, item_in.original_product_name)
        match_cls = match_res.match_classification
        if match_res.candidate_product_ids and match_cls in {
            "EXACT_VARIANT",
            "COMPARABLE_COMMODITY",
        }:
            canonical_id = match_res.candidate_product_ids[0]
        else:
            canonical_id = match_res.candidate_product_ids[0] if match_res.candidate_product_ids else None
            reasons.append(f"Product match '{match_cls}' requires user confirmation.")

    needs_clarification = bool(reasons)
    return QuotationItem(
        quotation_id=quotation_id,
        original_product_name=item_in.original_product_name.strip(),
        brand_name=item_in.brand_name.strip() if item_in.brand_name else None,
        canonical_product_id=canonical_id,
        quantity=item_in.quantity,
        unit=item_in.unit.strip(),
        quoted_price_minor=item_in.quoted_price_minor,
        price_basis=item_in.price_basis,
        normalized_quantity=norm_qty,
        normalized_unit=norm_unit,
        normalized_unit_price=norm_unit_price,
        match_classification=match_cls,
        needs_clarification=needs_clarification,
        clarification_reason=" ".join(reasons) if reasons else None,
        notes=item_in.notes.strip() if item_in.notes else None,
        confirmation_status="pending",
    )


def _serialize_quotation(db: Session, q: Quotation) -> QuotationDetailOut:
    shop = db.get(PrivateShopLabel, q.private_shop_label_id)
    items = list(
        db.scalars(select(QuotationItem).where(QuotationItem.quotation_id == q.id))
    )
    val = evaluate_quotation_validity(q.quotation_date, q.validity_end)

    # Reflect expired status in display if confirmed/draft and past validity_end
    effective_status = q.review_status
    if val["validity_status"] == "expired_quotation" and q.review_status not in {"archived"}:
        effective_status = "expired"

    item_outs: list[QuotationItemDetailOut] = []
    total_minor = 0
    clar_count = 0
    for it in items:
        cp = db.get(CanonicalProduct, it.canonical_product_id) if it.canonical_product_id else None
        if it.price_basis == "PRICE_PER_UNIT":
            line_total = int((Decimal(it.quoted_price_minor) * it.quantity).quantize(Decimal("1")))
        elif it.price_basis == "TOTAL_FOR_QUANTITY":
            line_total = it.quoted_price_minor
        else:
            line_total = 0
        total_minor += line_total
        if it.needs_clarification:
            clar_count += 1
        item_outs.append(
            QuotationItemDetailOut(
                id=it.id,
                original_product_name=it.original_product_name,
                brand_name=it.brand_name,
                canonical_product_id=it.canonical_product_id,
                canonical_product_name=cp.canonical_name if cp else None,
                quantity=str(it.quantity.normalize()),
                unit=it.unit,
                quoted_price_minor=it.quoted_price_minor,
                quoted_price_pkr=minor_to_pkr_str(it.quoted_price_minor),
                price_basis=it.price_basis,
                line_total_minor=line_total,
                line_total_pkr=minor_to_pkr_str(line_total),
                normalized_quantity=str(it.normalized_quantity.normalize()) if it.normalized_quantity is not None else None,
                normalized_unit=it.normalized_unit,
                normalized_unit_price=f"{it.normalized_unit_price:.4f}" if it.normalized_unit_price is not None else None,
                match_classification=it.match_classification,
                needs_clarification=it.needs_clarification,
                clarification_reason=it.clarification_reason,
                confirmation_status=it.confirmation_status,
                notes=it.notes,
            )
        )

    return QuotationDetailOut(
        id=q.id,
        shop_label=shop.shop_label if shop else "Private Shop",
        neighborhood=shop.neighborhood if shop else None,
        city_id=q.city_id,
        quotation_date=q.quotation_date,
        validity_end=q.validity_end,
        validity_status=val["validity_status"],
        validity_label=val["label"],
        validity_note=val["note"],
        source_type=q.source_type,
        review_status=effective_status,
        sharing_consent_status=q.sharing_consent_status,
        confirmed_at=q.confirmed_at,
        total_minor=total_minor,
        total_pkr=minor_to_pkr_str(total_minor),
        needs_clarification_count=clar_count,
        notes=q.notes,
        items=item_outs,
    )


@router.get("/private-shops", response_model=list[PrivateShopOut])
def list_private_shops(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[PrivateShopOut]:
    shops = list(
        db.scalars(
            select(PrivateShopLabel)
            .where(PrivateShopLabel.household_id == household.id)
            .order_by(PrivateShopLabel.shop_label)
        )
    )
    return [
        PrivateShopOut(
            id=s.id,
            shop_label=s.shop_label,
            city_id=s.city_id,
            neighborhood=s.neighborhood,
        )
        for s in shops
    ]


@router.post("/private-shops", response_model=PrivateShopOut, status_code=status.HTTP_201_CREATED)
def create_private_shop(
    payload: PrivateShopCreate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> PrivateShopOut:
    if not db.get(City, payload.city_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown city_id '{payload.city_id}'.",
        )
    shop = _get_or_create_shop(db, household.id, payload.shop_label, payload.city_id, payload.neighborhood)
    db.commit()
    return PrivateShopOut(
        id=shop.id,
        shop_label=shop.shop_label,
        city_id=shop.city_id,
        neighborhood=shop.neighborhood,
    )


@router.post("/quotations/parse-text", response_model=list[ParsedCandidateOut])
def parse_quotation_text(
    payload: ParseQuotationTextIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[ParsedCandidateOut]:
    """Deterministically parse pasted Kiryana quotation text without mutating household data."""
    _ = household
    candidates = _text_parser.parse_text(db, payload.text)
    return [
        ParsedCandidateOut(
            original_line=c.original_line,
            product_name=c.product_name,
            quantity=str(c.quantity.normalize()) if c.quantity is not None else None,
            unit=c.unit,
            quoted_price_pkr=str(c.quoted_price_pkr) if c.quoted_price_pkr is not None else None,
            price_basis=c.price_basis,
            canonical_product_id=c.canonical_product_id,
            canonical_product_name=c.canonical_product_name,
            match_classification=c.match_classification,
            normalized_quantity=str(c.normalized_quantity.normalize()) if c.normalized_quantity is not None else None,
            normalized_unit=c.normalized_unit,
            normalized_unit_price=f"{c.normalized_unit_price:.4f}" if c.normalized_unit_price is not None else None,
            missing_fields=c.missing_fields,
            needs_clarification=c.needs_clarification,
            clarification_reason=c.clarification_reason,
        )
        for c in candidates
    ]


@router.get("/quotations", response_model=list[QuotationDetailOut])
def list_quotations(
    review_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[QuotationDetailOut]:
    stmt = (
        select(Quotation)
        .where(Quotation.household_id == household.id)
        .order_by(Quotation.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if review_status:
        stmt = stmt.where(Quotation.review_status == review_status)
    rows = list(db.scalars(stmt))
    return [_serialize_quotation(db, q) for q in rows]


@router.post("/quotations", response_model=QuotationDetailOut, status_code=status.HTTP_201_CREATED)
def create_quotation(
    payload: QuotationCreateIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> QuotationDetailOut:
    if not db.get(City, payload.city_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown city_id '{payload.city_id}'.",
        )
    if payload.validity_end is not None and payload.validity_end < payload.quotation_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="validity_end cannot be earlier than quotation_date.",
        )

    shop = _get_or_create_shop(db, household.id, payload.shop_label, payload.city_id, payload.neighborhood)
    quotation = Quotation(
        household_id=household.id,
        private_shop_label_id=shop.id,
        city_id=payload.city_id,
        quotation_date=payload.quotation_date,
        validity_end=payload.validity_end,
        source_type=payload.source_type,
        review_status="draft",
        sharing_consent_status=payload.sharing_consent_status,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(quotation)
    db.flush()

    any_clar = False
    for item_in in payload.items:
        qi = _build_quotation_item(db, quotation.id, item_in)
        if qi.needs_clarification:
            any_clar = True
        db.add(qi)

    quotation.review_status = "review_required" if any_clar else "draft"

    # Record optional consent preference only (never publishes crowdsourced prices in Phase 5)
    db.add(
        ConsentRecord(
            household_id=household.id,
            consent_type="data_sharing",
            consent_version="phase5-1.0",
            granted=(payload.sharing_consent_status == "opted_in_anonymized"),
            revoked_at=None if payload.sharing_consent_status == "opted_in_anonymized" else utcnow(),
        )
    )

    db.commit()
    return _serialize_quotation(db, quotation)


@router.get("/quotations/{quotation_id}", response_model=QuotationDetailOut)
def get_quotation(
    quotation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> QuotationDetailOut:
    q = db.scalar(
        select(Quotation).where(
            Quotation.id == quotation_id,
            Quotation.household_id == household.id,
        )
    )
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    return _serialize_quotation(db, q)


@router.patch("/quotations/{quotation_id}", response_model=QuotationDetailOut)
def update_quotation(
    quotation_id: str,
    payload: QuotationUpdateIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> QuotationDetailOut:
    q = db.scalar(
        select(Quotation).where(
            Quotation.id == quotation_id,
            Quotation.household_id == household.id,
        )
    )
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    if q.review_status in {"confirmed", "archived"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot edit a quotation in '{q.review_status}' status.",
        )

    if payload.city_id is not None:
        if not db.get(City, payload.city_id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown city_id '{payload.city_id}'.",
            )
        q.city_id = payload.city_id

    if payload.shop_label is not None:
        shop = _get_or_create_shop(db, household.id, payload.shop_label, q.city_id, payload.neighborhood)
        q.private_shop_label_id = shop.id

    if payload.quotation_date is not None:
        q.quotation_date = payload.quotation_date
    if payload.validity_end is not None:
        q.validity_end = payload.validity_end
    if q.validity_end is not None and q.validity_end < q.quotation_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="validity_end cannot be earlier than quotation_date.",
        )
    if payload.sharing_consent_status is not None:
        q.sharing_consent_status = payload.sharing_consent_status
    if payload.notes is not None:
        q.notes = payload.notes.strip() or None

    if payload.items is not None:
        db.execute(delete(QuotationItem).where(QuotationItem.quotation_id == q.id))
        db.flush()
        any_clar = False
        for item_in in payload.items:
            qi = _build_quotation_item(db, q.id, item_in)
            if qi.needs_clarification:
                any_clar = True
            db.add(qi)
        q.review_status = "review_required" if any_clar else "draft"

    q.updated_at = utcnow()
    record_household_event(
        db,
        household_id=household.id,
        event_type="QUOTATION_UPDATED",
        entity_type="quotation",
        entity_id=q.id,
        payload={"review_status": q.review_status},
        idempotency_key=f"quotation_updated:{household.id}:{q.id}:{q.updated_at.isoformat()}",
    )
    db.commit()
    return _serialize_quotation(db, q)


@router.post("/quotations/{quotation_id}/confirm", response_model=QuotationDetailOut)
def confirm_quotation(
    quotation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> QuotationDetailOut:
    q = db.scalar(
        select(Quotation).where(
            Quotation.id == quotation_id,
            Quotation.household_id == household.id,
        )
    )
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    if q.review_status == "confirmed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Quotation is already confirmed.",
        )
    if q.review_status == "archived":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot confirm an archived quotation.",
        )

    items = list(db.scalars(select(QuotationItem).where(QuotationItem.quotation_id == q.id)))
    if not items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quotation must contain at least one item.",
        )

    # Block confirmation if any item has UNKNOWN price basis or unresolved clarification
    unresolved = [
        it.original_product_name
        for it in items
        if it.price_basis == "UNKNOWN" or it.needs_clarification or it.normalized_unit_price is None
    ]
    if unresolved:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Resolve ambiguous or unmapped items before confirming: {', '.join(unresolved)}",
        )

    # Ensure user_kiryana DataSource exists
    if db.get(DataSource, "user_kiryana") is None:
        db.add(
            DataSource(
                id="user_kiryana",
                source_name="User-Reported Kiryana Quotations",
                source_type="user_quotation",
                access_method="manual_user_entry",
                verification_status="user_reported",
                freshness_policy="quotation_validity",
            )
        )
        db.flush()

    now = utcnow()
    q.review_status = "confirmed"
    q.confirmed_at = now
    q.updated_at = now

    obs_created = 0
    for it in items:
        it.confirmation_status = "confirmed"
        if it.canonical_product_id and it.normalized_quantity and it.normalized_unit and it.normalized_unit_price is not None:
            if it.price_basis == "PRICE_PER_UNIT":
                line_total_minor = int((Decimal(it.quoted_price_minor) * it.quantity).quantize(Decimal("1")))
            else:
                line_total_minor = it.quoted_price_minor

            dedup_key = f"quotation:{household.id}:{q.id}:{it.id}"
            if not db.scalar(select(PriceObservation.id).where(PriceObservation.dedup_key == dedup_key)):
                db.add(
                    PriceObservation(
                        canonical_product_id=it.canonical_product_id,
                        city_id=q.city_id,
                        optional_private_shop_label_id=q.private_shop_label_id,
                        optional_household_id=household.id,
                        data_source_id="user_kiryana",
                        source_reference=f"quotation:{q.id}",
                        price_kind="USER_REPORTED_QUOTATION",
                        amount_minor=line_total_minor,
                        currency="PKR",
                        original_package_quantity=it.quantity,
                        original_package_unit=it.unit,
                        normalized_quantity=it.normalized_quantity,
                        normalized_unit=it.normalized_unit,
                        normalized_unit_price=it.normalized_unit_price,
                        observation_date=q.quotation_date,
                        validity_end=q.validity_end,
                        availability_status="unknown",
                        verification_status="user_reported",
                        match_classification=it.match_classification,
                        location_scope="CITY_VERIFIED",
                        original_product_name=it.original_product_name,
                        brand_name=it.brand_name,
                        is_demo=False,
                        dedup_key=dedup_key,
                    )
                )
                obs_created += 1

    record_household_event(
        db,
        household_id=household.id,
        event_type="QUOTATION_CONFIRMED",
        entity_type="quotation",
        entity_id=q.id,
        payload={"observations_created": obs_created, "city_id": q.city_id},
        idempotency_key=f"quotation_confirmed:{household.id}:{q.id}",
    )

    db.commit()
    return _serialize_quotation(db, q)


@router.post("/quotations/{quotation_id}/archive", response_model=QuotationDetailOut)
def archive_quotation(
    quotation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> QuotationDetailOut:
    q = db.scalar(
        select(Quotation).where(
            Quotation.id == quotation_id,
            Quotation.household_id == household.id,
        )
    )
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    q.review_status = "archived"
    q.updated_at = utcnow()
    db.commit()
    return _serialize_quotation(db, q)


@router.delete("/quotations/{quotation_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_quotation(
    quotation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> Response:
    q = db.scalar(
        select(Quotation).where(
            Quotation.id == quotation_id,
            Quotation.household_id == household.id,
        )
    )
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    # Delete private price observations derived from this quotation
    db.execute(
        delete(PriceObservation).where(
            PriceObservation.optional_household_id == household.id,
            PriceObservation.source_reference == f"quotation:{q.id}",
        )
    )
    db.delete(q)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/quotations/{quotation_id}/prices", response_model=list[QuotationPriceOut])
def get_quotation_prices(
    quotation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[QuotationPriceOut]:
    q = db.scalar(
        select(Quotation).where(
            Quotation.id == quotation_id,
            Quotation.household_id == household.id,
        )
    )
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    shop = db.get(PrivateShopLabel, q.private_shop_label_id)
    rows = db.execute(
        select(PriceObservation, CanonicalProduct)
        .join(CanonicalProduct, PriceObservation.canonical_product_id == CanonicalProduct.id)
        .where(
            PriceObservation.optional_household_id == household.id,
            PriceObservation.source_reference == f"quotation:{q.id}",
            PriceObservation.price_kind == "USER_REPORTED_QUOTATION",
        )
    ).all()
    return [
        QuotationPriceOut(
            id=obs.id,
            canonical_product_id=obs.canonical_product_id,
            canonical_product_name=cp.canonical_name,
            original_product_name=obs.original_product_name,
            shop_label=shop.shop_label if shop else "Private Shop",
            city_id=obs.city_id,
            price_kind=obs.price_kind,
            amount_minor=obs.amount_minor,
            amount_pkr=minor_to_pkr_str(obs.amount_minor),
            original_package_quantity=str(obs.original_package_quantity.normalize()),
            original_package_unit=obs.original_package_unit,
            normalized_quantity=str(obs.normalized_quantity.normalize()),
            normalized_unit=obs.normalized_unit,
            normalized_unit_price=f"{obs.normalized_unit_price:.4f}",
            observation_date=obs.observation_date,
            validity_end=obs.validity_end,
            verification_status=obs.verification_status,
        )
        for obs, cp in rows
    ]


@router.post("/quotations/extract-image")
async def extract_quotation_image_endpoint(
    request: Request,
    file: UploadFile = File(...),
    consent_granted: bool = Form(False),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Extract a Kiryana shop quotation / price board / user-authorized screenshot via Gemini.

    Always preserves source_classification='USER_REPORTED_QUOTATION', requires user review
    and confirmation before saving, never auto-publishes, and never creates purchases.
    """
    settings: Settings = request.app.state.settings
    raw_bytes = await file.read(settings.ai_max_file_size_bytes + 1)
    provider = getattr(request.app.state, "gemini_extraction_provider", None)
    try:
        envelope = extract_kiryana_quotation_image(
            settings,
            raw_bytes=raw_bytes,
            declared_content_type=file.content_type,
            consent_granted=consent_granted,
            session_key=household.id,
            db=db,
            provider=provider,
        )
    except ImageUploadError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc

    db.add(
        ConsentRecord(
            household_id=household.id,
            consent_type="receipt_processing",
            consent_version="phase8-gemini-quotation-v1",
            granted=True,
        )
    )
    db.commit()

    return {
        "source_classification": "USER_REPORTED_QUOTATION",
        "review_required": True,
        "extracted": envelope.extracted,
        "product_matches": envelope.product_matches,
        "warnings": envelope.warnings,
        "model_used": envelope.model_used,
        "prompt_version": envelope.prompt_version,
        "duration_ms": envelope.duration_ms,
        "usage": envelope.usage,
        "image_metadata": envelope.image_metadata,
    }
