"""Phase 8 HaqCheck 2.0 API endpoints: multimodal extraction, receipt lifecycle, 3-layer audit, reports, complaint drafts, and purchase linking.

Security & Privacy:
- Every endpoint is strictly session-scoped via get_current_household (never trusts arbitrary household_id).
- CSRF protection applies automatically to all state-changing methods via middleware.
- Raw receipt/shelf images are NEVER persisted on disk or in the database.
- Extraction and auditing NEVER deduct household budget.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.security.approved_samples import enforce_public_demo_sample_only
from app.models.base import utcnow
from app.models.catalog import City
from app.models.household import ConsentRecord, Household
from app.models.operations import (
    AuditFinding,
    Receipt,
    ReceiptAudit,
    ReceiptEvidence,
    ReceiptItem,
    ShelfPriceEvidence,
)
from app.security.session import get_current_household, get_db
from app.services.ai.ai_error_handler import GeminiServiceError
from app.services.ai.gemini_client import MultimodalExtractionProvider
from app.services.ai.upload_validator import ImageUploadError
from app.services.events import record_household_event
from app.services.haqcheck.receipt_service import (
    compare_shelf_and_receipt_prices,
    extract_receipt_image,
    extract_shelf_price_image,
    generate_evidence_report,
    get_purchase_preview_for_receipt,
    link_confirmed_receipt_to_purchase,
    prepare_complaint_draft,
    record_confirmed_receipt_purchase,
    verify_confirmed_receipt,
)
from app.services.haqcheck.shelf_price_audit import ShelfComparisonInput
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConverter
from app.utils.finance import minor_to_pkr_str

router = APIRouter(prefix="/haqcheck", tags=["haqcheck"])

_converter = UnitConverter()
_normalizer = ProductNormalizer(_converter)
_matcher = ProductMatcher(_normalizer)


def _get_provider(request: Request) -> MultimodalExtractionProvider | None:
    return getattr(request.app.state, "gemini_extraction_provider", None)


# --- Schemas ---


class HaqReceiptItemIn(BaseModel):
    line_number: int = Field(default=1, ge=1, le=500)
    original_product_name: str = Field(..., min_length=1, max_length=200)
    brand_name: str | None = Field(default=None, max_length=120)
    canonical_product_id: str | None = Field(default=None, max_length=64)
    package_quantity: Decimal | None = Field(default=None, gt=0)
    package_unit: str | None = Field(default=None, max_length=24)
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    unit_price_minor: int = Field(..., ge=0)
    line_total_minor: int = Field(..., ge=0)
    discount_minor: int = Field(default=0, ge=0)
    tax_minor: int = Field(default=0, ge=0)
    price_basis: Literal[
        "UNIT_PRICE_AND_TOTAL",
        "TOTAL_FOR_QUANTITY",
        "PRICE_PER_UNIT",
        "AMBIGUOUS",
        "UNKNOWN",
    ] = "UNIT_PRICE_AND_TOTAL"
    is_grocery: bool = True
    review_required: bool = False
    unreadable_fields: list[str] = Field(default_factory=list)


class HaqReceiptCreateIn(BaseModel):
    store_label: str = Field(..., min_length=1, max_length=160)
    merchant_branch: str | None = Field(default=None, max_length=160)
    receipt_reference: str | None = Field(default=None, max_length=120)
    city_id: str = Field(..., min_length=1, max_length=64)
    receipt_date: date
    currency: Literal["PKR"] = "PKR"
    subtotal_minor: int | None = Field(default=None, ge=0)
    discount_total_minor: int = Field(default=0, ge=0)
    tax_total_minor: int = Field(default=0, ge=0)
    additional_charges_minor: int = Field(default=0, ge=0)
    grand_total_minor: int = Field(..., ge=0)
    payment_amount_minor: int | None = Field(default=None, ge=0)
    change_amount_minor: int | None = Field(default=None, ge=0)
    document_type: Literal["manual", "printed_receipt", "handwritten_receipt", "unknown"] = "manual"
    tax_basis: Literal["exclusive", "inclusive", "unknown"] = "exclusive"
    extraction_status: Literal["manual", "extracted", "review_required"] = "manual"
    unreadable_fields: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    items: list[HaqReceiptItemIn] = Field(..., min_length=1, max_length=100)


class HaqReceiptUpdateIn(BaseModel):
    store_label: str | None = Field(default=None, min_length=1, max_length=160)
    merchant_branch: str | None = Field(default=None, max_length=160)
    receipt_reference: str | None = Field(default=None, max_length=120)
    city_id: str | None = Field(default=None, min_length=1, max_length=64)
    receipt_date: date | None = None
    subtotal_minor: int | None = Field(default=None, ge=0)
    discount_total_minor: int | None = Field(default=None, ge=0)
    tax_total_minor: int | None = Field(default=None, ge=0)
    additional_charges_minor: int | None = Field(default=None, ge=0)
    grand_total_minor: int | None = Field(default=None, ge=0)
    tax_basis: Literal["exclusive", "inclusive", "unknown"] | None = None
    unreadable_fields: list[str] | None = None
    items: list[HaqReceiptItemIn] | None = Field(default=None, min_length=1, max_length=100)


class ShelfCompareIn(BaseModel):
    receipt_item_id: str
    store_label: str = Field(..., min_length=1, max_length=160)
    merchant_branch: str | None = Field(default=None, max_length=160)
    observation_date: date
    product_name: str = Field(..., min_length=1, max_length=200)
    brand_name: str | None = Field(default=None, max_length=120)
    product_variant: str | None = Field(default=None, max_length=160)
    barcode: str | None = Field(default=None, max_length=64)
    package_quantity: Decimal | None = Field(default=None, gt=0)
    package_unit: str | None = Field(default=None, max_length=24)
    displayed_price_minor: int = Field(..., ge=0)
    regular_price_minor: int | None = Field(default=None, ge=0)
    promotional_price_minor: int | None = Field(default=None, ge=0)
    offer_conditions: str | None = Field(default=None, max_length=300)
    membership_required: bool | None = None
    user_has_membership: bool | None = None
    offer_conditions_resolved: bool = True
    quantity_restriction: str | None = Field(default=None, max_length=120)
    offer_valid_from: date | None = None
    offer_valid_until: date | None = None
    compatibility_confirmed: bool = False


class ComplaintDraftIn(BaseModel):
    language: Literal["en", "ur"] = "en"
    user_notes: str | None = Field(default=None, max_length=500)


class RecordPurchaseIn(BaseModel):
    idempotency_key: str = Field(..., min_length=4, max_length=128)
    confirmed_grocery_total_minor: int | None = Field(default=None, ge=0)
    excluded_item_ids: list[str] = Field(default_factory=list)
    include_additional_charges: bool = True
    acknowledge_potential_duplicates: bool = False


class LinkPurchaseIn(BaseModel):
    purchase_id: str = Field(..., min_length=1, max_length=64)


# --- Helpers ---


def _serialize_haq_receipt(db: Session, receipt: Receipt) -> dict[str, Any]:
    items = db.scalars(
        select(ReceiptItem)
        .where(ReceiptItem.receipt_id == receipt.id)
        .order_by(ReceiptItem.line_number.asc())
    ).all()
    latest_audit = db.scalar(
        select(ReceiptAudit)
        .where(ReceiptAudit.receipt_id == receipt.id)
        .order_by(ReceiptAudit.audit_version.desc())
        .limit(1)
    )
    shelf_evidences = db.scalars(
        select(ShelfPriceEvidence).where(ShelfPriceEvidence.receipt_id == receipt.id)
    ).all()

    return {
        "id": receipt.id,
        "store_label": receipt.store_label,
        "merchant_branch": receipt.merchant_branch,
        "receipt_reference": receipt.receipt_reference,
        "city_id": receipt.city_id,
        "receipt_date": receipt.receipt_date.isoformat(),
        "currency": receipt.currency,
        "subtotal_minor": receipt.subtotal_minor,
        "subtotal_pkr": minor_to_pkr_str(receipt.subtotal_minor),
        "discount_total_minor": receipt.discount_total_minor,
        "discount_total_pkr": minor_to_pkr_str(receipt.discount_total_minor),
        "tax_total_minor": receipt.tax_total_minor,
        "tax_total_pkr": minor_to_pkr_str(receipt.tax_total_minor),
        "additional_charges_minor": receipt.additional_charges_minor,
        "additional_charges_pkr": minor_to_pkr_str(receipt.additional_charges_minor),
        "grand_total_minor": receipt.grand_total_minor,
        "grand_total_pkr": minor_to_pkr_str(receipt.grand_total_minor),
        "document_type": receipt.document_type,
        "tax_basis": receipt.tax_basis,
        "extraction_status": receipt.extraction_status,
        "confirmation_status": receipt.confirmation_status,
        "lifecycle_status": receipt.lifecycle_status,
        "unreadable_fields": json.loads(receipt.unreadable_fields_json or "[]"),
        "extraction_warnings": json.loads(receipt.extraction_warnings_json or "[]"),
        "confirmed_at": receipt.confirmed_at.isoformat() if receipt.confirmed_at else None,
        "linked_purchase_id": receipt.linked_purchase_id,
        "created_at": receipt.created_at.isoformat(),
        "has_audit_report": bool(latest_audit and latest_audit.report_json and latest_audit.report_json != "{}"),
        "latest_audit_version": latest_audit.audit_version if latest_audit else None,
        "shelf_evidence_count": len(shelf_evidences),
        "items": [
            {
                "id": it.id,
                "line_number": it.line_number,
                "original_product_name": it.original_product_name,
                "brand_name": it.brand_name,
                "canonical_product_id": it.canonical_product_id,
                "package_quantity": str(Decimal(it.package_quantity).normalize())
                if it.package_quantity is not None
                else None,
                "package_unit": it.package_unit,
                "quantity": str(Decimal(it.quantity).normalize()),
                "unit": it.unit,
                "unit_price_minor": it.unit_price_minor,
                "unit_price_pkr": minor_to_pkr_str(it.unit_price_minor),
                "line_total_minor": it.line_total_minor,
                "line_total_pkr": minor_to_pkr_str(it.line_total_minor),
                "discount_minor": it.discount_minor,
                "tax_minor": it.tax_minor,
                "price_basis": it.price_basis,
                "is_grocery": it.is_grocery,
                "review_required": it.review_required,
                "unreadable_fields": json.loads(it.unreadable_fields_json or "[]"),
                "match_classification": it.match_classification,
                "confirmation_status": it.confirmation_status,
            }
            for it in items
        ],
    }


def _persist_receipt_items(db: Session, receipt_id: str, items_in: list[HaqReceiptItemIn]) -> None:
    for idx, it in enumerate(items_in, start=1):
        canonical_id = it.canonical_product_id
        match_cls = "EXACT_VARIANT" if canonical_id else "UNMATCHED"
        if not canonical_id:
            match_res = _matcher.match(db, it.original_product_name)
            match_cls = match_res.match_classification
            if match_res.candidate_product_ids and match_cls in {"EXACT_VARIANT", "COMPARABLE_COMMODITY"}:
                canonical_id = match_res.candidate_product_ids[0]

        db.add(
            ReceiptItem(
                receipt_id=receipt_id,
                line_number=it.line_number or idx,
                original_product_name=it.original_product_name.strip(),
                brand_name=it.brand_name.strip() if it.brand_name else None,
                canonical_product_id=canonical_id,
                package_quantity=it.package_quantity,
                package_unit=it.package_unit.strip() if it.package_unit else None,
                quantity=it.quantity,
                unit=it.unit.strip(),
                unit_price_minor=it.unit_price_minor,
                line_total_minor=it.line_total_minor,
                discount_minor=it.discount_minor,
                tax_minor=it.tax_minor,
                price_basis=it.price_basis,
                is_grocery=it.is_grocery,
                review_required=it.review_required,
                unreadable_fields_json=json.dumps(it.unreadable_fields),
                match_classification=match_cls,
                confirmation_status="pending",
            )
        )


# --- Endpoints ---


@router.post("/extract")
async def extract_receipt_endpoint(
    request: Request,
    file: UploadFile = File(...),
    consent_granted: bool = Form(False),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Validate and extract a printed or handwritten receipt image via Gemini (requires explicit consent)."""
    settings: Settings = request.app.state.settings
    raw_bytes = await file.read(settings.ai_max_file_size_bytes + 1)
    enforce_public_demo_sample_only(settings, raw_bytes)
    try:
        envelope = extract_receipt_image(
            settings,
            raw_bytes=raw_bytes,
            declared_content_type=file.content_type,
            consent_granted=consent_granted,
            session_key=household.id,
            db=db,
            provider=_get_provider(request),
        )
    except ImageUploadError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc

    # Record privacy consent audit record (metadata only, never stores image)
    db.add(
        ConsentRecord(
            household_id=household.id,
            consent_type="receipt_processing",
            consent_version="phase8-gemini-v1",
            granted=True,
        )
    )
    db.commit()

    return {
        "lifecycle_status": "REVIEW_REQUIRED",
        "review_required": envelope.review_required,
        "extracted": envelope.extracted,
        "product_matches": envelope.product_matches,
        "warnings": envelope.warnings,
        "model_used": envelope.model_used,
        "prompt_version": envelope.prompt_version,
        "duration_ms": envelope.duration_ms,
        "usage": envelope.usage,
        "image_metadata": envelope.image_metadata,
    }


@router.post("/shelf/extract")
async def extract_shelf_endpoint(
    request: Request,
    file: UploadFile = File(...),
    consent_granted: bool = Form(False),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Validate and extract a supermarket shelf-label photograph via Gemini (requires explicit consent)."""
    settings: Settings = request.app.state.settings
    raw_bytes = await file.read(settings.ai_max_file_size_bytes + 1)
    enforce_public_demo_sample_only(settings, raw_bytes)
    try:
        envelope = extract_shelf_price_image(
            settings,
            raw_bytes=raw_bytes,
            declared_content_type=file.content_type,
            consent_granted=consent_granted,
            session_key=household.id,
            db=db,
            provider=_get_provider(request),
        )
    except ImageUploadError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc

    db.add(
        ConsentRecord(
            household_id=household.id,
            consent_type="receipt_processing",
            consent_version="phase8-gemini-shelf-v1",
            granted=True,
        )
    )
    db.commit()

    return {
        "review_required": envelope.review_required,
        "extracted": envelope.extracted,
        "product_matches": envelope.product_matches,
        "warnings": envelope.warnings,
        "model_used": envelope.model_used,
        "prompt_version": envelope.prompt_version,
        "duration_ms": envelope.duration_ms,
        "usage": envelope.usage,
        "image_metadata": envelope.image_metadata,
    }


@router.post("/receipts", status_code=status.HTTP_201_CREATED)
def create_haqcheck_receipt(
    payload: HaqReceiptCreateIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Save a draft or extracted receipt for review (does NOT confirm or deduct budget)."""
    if not db.get(City, payload.city_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown city_id '{payload.city_id}'.",
        )

    computed_subtotal = sum(it.line_total_minor for it in payload.items)
    initial_lifecycle = (
        "REVIEW_REQUIRED"
        if (
            payload.unreadable_fields
            or any(it.review_required or it.unreadable_fields for it in payload.items)
            or payload.extraction_status in {"extracted", "review_required"}
        )
        else "DRAFT"
    )

    receipt = Receipt(
        household_id=household.id,
        store_label=payload.store_label.strip(),
        merchant_branch=payload.merchant_branch.strip() if payload.merchant_branch else None,
        receipt_reference=payload.receipt_reference.strip() if payload.receipt_reference else None,
        city_id=payload.city_id,
        receipt_date=payload.receipt_date,
        currency=payload.currency,
        subtotal_minor=payload.subtotal_minor if payload.subtotal_minor is not None else computed_subtotal,
        discount_total_minor=payload.discount_total_minor,
        tax_total_minor=payload.tax_total_minor,
        additional_charges_minor=payload.additional_charges_minor,
        grand_total_minor=payload.grand_total_minor,
        payment_amount_minor=payload.payment_amount_minor,
        change_amount_minor=payload.change_amount_minor,
        document_type=payload.document_type,
        tax_basis=payload.tax_basis,
        extraction_status=payload.extraction_status,
        confirmation_status="pending",
        lifecycle_status=initial_lifecycle,
        unreadable_fields_json=json.dumps(payload.unreadable_fields),
        extraction_warnings_json=json.dumps(payload.extraction_warnings),
    )
    db.add(receipt)
    db.flush()

    _persist_receipt_items(db, receipt.id, payload.items)
    db.add(
        ReceiptEvidence(
            receipt_id=receipt.id,
            evidence_type="receipt" if payload.extraction_status != "manual" else "manual_entry",
            safe_metadata=json.dumps({"document_type": payload.document_type, "raw_image_persisted": False}),
            user_confirmation_status="pending",
            retention_status="metadata_only",
        )
    )
    db.commit()
    db.refresh(receipt)
    return _serialize_haq_receipt(db, receipt)


@router.get("/receipts")
def list_haqcheck_receipts(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List session-scoped HaqCheck receipts."""
    rows = db.scalars(
        select(Receipt)
        .where(Receipt.household_id == household.id)
        .order_by(Receipt.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [_serialize_haq_receipt(db, r) for r in rows]


@router.get("/receipts/{receipt_id}")
def get_haqcheck_receipt(
    receipt_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get a single session-scoped HaqCheck receipt."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household.id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    return _serialize_haq_receipt(db, receipt)


@router.patch("/receipts/{receipt_id}")
def update_haqcheck_receipt(
    receipt_id: str,
    payload: HaqReceiptUpdateIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update editable receipt fields and items during human review."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household.id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    if receipt.lifecycle_status == "ARCHIVED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Archived receipts cannot be edited.")

    if payload.city_id is not None:
        if not db.get(City, payload.city_id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown city_id '{payload.city_id}'.",
            )
        receipt.city_id = payload.city_id
    if payload.store_label is not None:
        receipt.store_label = payload.store_label.strip()
    if payload.merchant_branch is not None:
        receipt.merchant_branch = payload.merchant_branch.strip() or None
    if payload.receipt_reference is not None:
        receipt.receipt_reference = payload.receipt_reference.strip() or None
    if payload.receipt_date is not None:
        receipt.receipt_date = payload.receipt_date
    if payload.subtotal_minor is not None:
        receipt.subtotal_minor = payload.subtotal_minor
    if payload.discount_total_minor is not None:
        receipt.discount_total_minor = payload.discount_total_minor
    if payload.tax_total_minor is not None:
        receipt.tax_total_minor = payload.tax_total_minor
    if payload.additional_charges_minor is not None:
        receipt.additional_charges_minor = payload.additional_charges_minor
    if payload.grand_total_minor is not None:
        receipt.grand_total_minor = payload.grand_total_minor
    if payload.tax_basis is not None:
        receipt.tax_basis = payload.tax_basis
    if payload.unreadable_fields is not None:
        receipt.unreadable_fields_json = json.dumps(payload.unreadable_fields)

    if payload.items is not None:
        db.execute(delete(ReceiptItem).where(ReceiptItem.receipt_id == receipt.id))
        db.flush()
        _persist_receipt_items(db, receipt.id, payload.items)

    # Editing resets confirmation until user re-confirms
    if receipt.lifecycle_status in {"CONFIRMED", "AUDITED"}:
        receipt.lifecycle_status = "REVIEW_REQUIRED"
        receipt.confirmation_status = "pending"

    db.commit()
    db.refresh(receipt)
    return _serialize_haq_receipt(db, receipt)


@router.post("/receipts/{receipt_id}/confirm")
def confirm_haqcheck_receipt(
    receipt_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly confirm reviewed receipt details (emits RECEIPT_CONFIRMED; does NOT deduct budget)."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household.id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")

    items = db.scalars(select(ReceiptItem).where(ReceiptItem.receipt_id == receipt.id)).all()
    if not items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Receipt must have at least one item before confirmation.",
        )

    receipt.confirmation_status = "confirmed"
    receipt.lifecycle_status = "CONFIRMED"
    receipt.confirmed_at = utcnow()
    for it in items:
        it.confirmation_status = "confirmed"
        it.review_required = False

    record_household_event(
        db,
        household_id=household.id,
        event_type="RECEIPT_CONFIRMED",
        entity_type="receipt",
        entity_id=receipt.id,
        payload={
            "store_label": receipt.store_label,
            "grand_total_minor": receipt.grand_total_minor,
            "item_count": len(items),
        },
        idempotency_key=f"receipt_confirmed:{receipt.id}",
    )
    db.commit()
    db.refresh(receipt)
    return _serialize_haq_receipt(db, receipt)


@router.post("/receipts/{receipt_id}/audit")
def audit_haqcheck_receipt(
    receipt_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run deterministic 3-layer HaqCheck audit + separate PBS benchmark (does NOT deduct budget)."""
    return verify_confirmed_receipt(db, household_id=household.id, receipt_id=receipt_id)


@router.post("/receipts/{receipt_id}/shelf-compare")
def shelf_compare_endpoint(
    receipt_id: str,
    payload: ShelfCompareIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compare a user-confirmed shelf label against a specific receipt item."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household.id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")

    item = db.scalar(
        select(ReceiptItem).where(
            ReceiptItem.id == payload.receipt_item_id,
            ReceiptItem.receipt_id == receipt.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt item not found.")

    comp_input = ShelfComparisonInput(
        receipt_store_label=receipt.store_label,
        receipt_branch=receipt.merchant_branch,
        receipt_date=receipt.receipt_date,
        receipt_product_name=item.original_product_name,
        receipt_brand=item.brand_name,
        receipt_package_quantity=Decimal(item.package_quantity) if item.package_quantity else None,
        receipt_package_unit=item.package_unit,
        receipt_purchased_quantity=Decimal(item.quantity),
        receipt_unit_price_minor=item.unit_price_minor,
        shelf_store_label=payload.store_label,
        shelf_branch=payload.merchant_branch,
        shelf_observation_date=payload.observation_date,
        shelf_product_name=payload.product_name,
        shelf_brand=payload.brand_name,
        shelf_package_quantity=payload.package_quantity,
        shelf_package_unit=payload.package_unit,
        shelf_displayed_price_minor=payload.displayed_price_minor,
        shelf_promotional_price_minor=payload.promotional_price_minor,
        shelf_offer_valid_from=payload.offer_valid_from,
        shelf_offer_valid_until=payload.offer_valid_until,
        shelf_membership_required=payload.membership_required,
        user_has_membership=payload.user_has_membership,
        shelf_offer_conditions=payload.offer_conditions,
        offer_conditions_resolved=payload.offer_conditions_resolved,
        compatibility_confirmed_by_user=payload.compatibility_confirmed,
    )
    result = compare_shelf_and_receipt_prices(comp_input)

    evidence = ShelfPriceEvidence(
        household_id=household.id,
        receipt_id=receipt.id,
        receipt_item_id=item.id,
        store_label=payload.store_label.strip(),
        merchant_branch=payload.merchant_branch.strip() if payload.merchant_branch else None,
        observation_date=payload.observation_date,
        product_name=payload.product_name.strip(),
        brand_name=payload.brand_name.strip() if payload.brand_name else None,
        product_variant=payload.product_variant.strip() if payload.product_variant else None,
        barcode=payload.barcode.strip() if payload.barcode else None,
        package_quantity=payload.package_quantity,
        package_unit=payload.package_unit.strip() if payload.package_unit else None,
        displayed_price_minor=payload.displayed_price_minor,
        regular_price_minor=payload.regular_price_minor,
        promotional_price_minor=payload.promotional_price_minor,
        offer_conditions=payload.offer_conditions,
        membership_required=payload.membership_required,
        quantity_restriction=payload.quantity_restriction,
        offer_valid_from=payload.offer_valid_from,
        offer_valid_until=payload.offer_valid_until,
        compatibility_confirmed=payload.compatibility_confirmed,
        comparison_result_json=json.dumps(result),
    )
    db.add(evidence)
    db.commit()
    db.refresh(evidence)

    return {
        "evidence_id": evidence.id,
        "receipt_id": receipt.id,
        "receipt_item_id": item.id,
        "comparison": result,
    }


@router.get("/receipts/{receipt_id}/report")
def get_haqcheck_report(
    receipt_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Fetch the latest structured Consumer Evidence Report for a household receipt."""
    return generate_evidence_report(db, household_id=household.id, receipt_id=receipt_id)


@router.post("/receipts/{receipt_id}/complaint-draft", status_code=status.HTTP_201_CREATED)
def create_complaint_draft_endpoint(
    receipt_id: str,
    payload: ComplaintDraftIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Generate a factual, draft-only complaint grounded in confirmed audit evidence (never auto-submitted)."""
    return prepare_complaint_draft(
        db,
        household_id=household.id,
        receipt_id=receipt_id,
        language=payload.language,
        user_notes=payload.user_notes,
    )


@router.get("/receipts/{receipt_id}/purchase-preview")
def purchase_preview_endpoint(
    receipt_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Preview grocery budget impact and duplicate purchase candidates before explicit confirmation."""
    return get_purchase_preview_for_receipt(db, household_id=household.id, receipt_id=receipt_id)


@router.post("/receipts/{receipt_id}/record-purchase", status_code=status.HTTP_201_CREATED)
def record_receipt_purchase_endpoint(
    receipt_id: str,
    payload: RecordPurchaseIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly record a confirmed receipt as a household grocery purchase."""
    return record_confirmed_receipt_purchase(
        db,
        household_id=household.id,
        receipt_id=receipt_id,
        idempotency_key=payload.idempotency_key,
        confirmed_grocery_total_minor=payload.confirmed_grocery_total_minor,
        excluded_item_ids=set(payload.excluded_item_ids),
        include_additional_charges=payload.include_additional_charges,
        acknowledge_potential_duplicates=payload.acknowledge_potential_duplicates,
    )


@router.post("/receipts/{receipt_id}/link-purchase")
def link_receipt_purchase_endpoint(
    receipt_id: str,
    payload: LinkPurchaseIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Link a confirmed receipt to an existing household purchase without deducting budget again."""
    return link_confirmed_receipt_to_purchase(
        db,
        household_id=household.id,
        receipt_id=receipt_id,
        purchase_id=payload.purchase_id,
    )
