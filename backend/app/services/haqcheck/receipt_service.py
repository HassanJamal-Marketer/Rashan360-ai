"""HaqCheck 2.0 Receipt Lifecycle Orchestrator and 12 ADK-Ready Typed Tool Contracts.

Preserves strict separation between:
- Extraction (DRAFT / EXTRACTED / REVIEW_REQUIRED) -> NO budget impact
- Confirmation (CONFIRMED) -> emits RECEIPT_CONFIRMED, NO budget impact
- Auditing (AUDITED) -> runs 3 layers + separate PBS benchmark, emits RECEIPT_AUDITED, NO budget impact
- Explicit Purchase Recording -> emits PURCHASE_CONFIRMED & RECEIPT_LINKED_TO_PURCHASE
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.base import utcnow
from app.models.catalog import City
from app.models.operations import (
    AuditFinding,
    ComplaintDraft,
    Receipt,
    ReceiptAudit,
    ReceiptItem,
    ShelfPriceEvidence,
)
from app.services.ai.extraction_service import ExtractionEnvelope, MultimodalExtractionService
from app.services.ai.gemini_client import MultimodalExtractionProvider
from app.services.events import record_household_event
from app.services.haqcheck.arithmetic_audit import (
    ArithmeticLineInput,
    ArithmeticReceiptInput,
    run_arithmetic_audit,
)
from app.services.haqcheck.complaint_draft import generate_grounded_complaint_draft
from app.services.haqcheck.evidence_report import (
    build_consumer_evidence_report,
    format_receipt_summary,
)
from app.services.haqcheck.notified_price_audit import NotifiedPriceAuditService
from app.services.haqcheck.pbs_benchmark_service import PBSBenchmarkService
from app.services.haqcheck.purchase_linking import (
    link_receipt_to_existing_purchase,
    preview_receipt_purchase_impact,
    record_receipt_as_purchase,
)
from app.services.haqcheck.shelf_price_audit import (
    ShelfComparisonInput,
    compare_shelf_and_receipt_price,
)
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConverter

_converter = UnitConverter()
_normalizer = ProductNormalizer(_converter)
_matcher = ProductMatcher(_normalizer)
_notified_service = NotifiedPriceAuditService()
_pbs_service = PBSBenchmarkService()


# =====================================================================
# 12 Typed Agent-Ready Tool Functions (Section 34 — Read/Write Split)
# =====================================================================


def extract_receipt_image(
    settings: Settings,
    *,
    raw_bytes: bytes,
    declared_content_type: str | None,
    consent_granted: bool,
    session_key: str,
    db: Session | None = None,
    provider: MultimodalExtractionProvider | None = None,
) -> ExtractionEnvelope:
    """READ-ONLY extraction tool: extracts receipt fields for human review (never confirms/deducts)."""
    svc = MultimodalExtractionService(settings, provider=provider)
    return svc.extract_receipt_image(
        raw_bytes,
        declared_content_type=declared_content_type,
        consent_granted=consent_granted,
        session_key=session_key,
        db=db,
    )


def extract_shelf_price_image(
    settings: Settings,
    *,
    raw_bytes: bytes,
    declared_content_type: str | None,
    consent_granted: bool,
    session_key: str,
    db: Session | None = None,
    provider: MultimodalExtractionProvider | None = None,
) -> ExtractionEnvelope:
    """READ-ONLY extraction tool: extracts shelf-label fields for human confirmation."""
    svc = MultimodalExtractionService(settings, provider=provider)
    return svc.extract_shelf_price_image(
        raw_bytes,
        declared_content_type=declared_content_type,
        consent_granted=consent_granted,
        session_key=session_key,
        db=db,
    )


def extract_kiryana_quotation_image(
    settings: Settings,
    *,
    raw_bytes: bytes,
    declared_content_type: str | None,
    consent_granted: bool,
    session_key: str,
    db: Session | None = None,
    provider: MultimodalExtractionProvider | None = None,
) -> ExtractionEnvelope:
    """READ-ONLY extraction tool: extracts Kiryana shop quotation fields (USER_REPORTED_QUOTATION)."""
    svc = MultimodalExtractionService(settings, provider=provider)
    return svc.extract_kiryana_quotation_image(
        raw_bytes,
        declared_content_type=declared_content_type,
        consent_granted=consent_granted,
        session_key=session_key,
        db=db,
    )


def normalize_receipt_items(db: Session, item_texts: list[str]) -> list[dict[str, Any]]:
    """READ-ONLY tool: normalizes and matches receipt item texts without auto-confirming fuzzy matches."""
    out: list[dict[str, Any]] = []
    for idx, text in enumerate(item_texts, start=1):
        res = _matcher.match(db, text)
        out.append(
            {
                "line_number": idx,
                "original_product_text": text,
                "canonical_product_id": res.candidate_product_ids[0] if res.candidate_product_ids else None,
                "match_classification": res.match_classification,
                "candidate_product_ids": list(res.candidate_product_ids[:5]),
                "requires_confirmation": res.match_classification != "EXACT_VARIANT",
            }
        )
    return out


def compare_shelf_and_receipt_prices(inp: ShelfComparisonInput) -> dict[str, Any]:
    """READ-ONLY tool: Layer 2 deterministic shelf-to-checkout comparison."""
    return compare_shelf_and_receipt_price(inp).to_dict()


def check_applicable_notified_price(
    db: Session,
    *,
    receipt_item_id: str | None,
    product_name: str,
    canonical_product_id: str | None,
    district: str | None,
    transaction_date: date | None,
    quantity: Decimal,
    unit: str,
    line_total_minor: int,
    grade: str | None = None,
    retail_context: str | None = None,
) -> dict[str, Any]:
    """READ-ONLY tool: Layer 3 verified official notified-price compliance check."""
    return _notified_service.audit_item(
        db,
        receipt_item_id=receipt_item_id,
        product_name=product_name,
        canonical_product_id=canonical_product_id,
        district=district,
        transaction_date=transaction_date,
        quantity=quantity,
        unit=unit,
        line_total_minor=line_total_minor,
        grade=grade,
        retail_context=retail_context,
    ).to_dict()


def compare_pbs_benchmark(
    db: Session,
    *,
    receipt_item_id: str | None,
    product_name: str,
    canonical_product_id: str | None,
    city_id: str,
    receipt_date: date,
    quantity: Decimal,
    unit: str,
    line_total_minor: int,
) -> dict[str, Any]:
    """READ-ONLY tool: separate PBS statistical market benchmark comparison."""
    return _pbs_service.compare_item(
        db,
        receipt_item_id=receipt_item_id,
        product_name=product_name,
        canonical_product_id=canonical_product_id,
        city_id=city_id,
        receipt_date=receipt_date,
        quantity=quantity,
        unit=unit,
        line_total_minor=line_total_minor,
    ).to_dict()


def verify_confirmed_receipt(
    db: Session,
    *,
    household_id: str,
    receipt_id: str,
) -> dict[str, Any]:
    """WRITE-AUDIT tool: runs all 3 HaqCheck layers + separate PBS benchmark on a CONFIRMED receipt."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household_id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    if receipt.lifecycle_status not in {"CONFIRMED", "AUDITED"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Receipt must be explicitly confirmed by the user before running the HaqCheck audit.",
        )

    items = db.scalars(
        select(ReceiptItem)
        .where(ReceiptItem.receipt_id == receipt.id)
        .order_by(ReceiptItem.line_number.asc())
    ).all()

    city = db.get(City, receipt.city_id)
    district_name = (
        getattr(city, "name", None) or getattr(city, "name_en", None) or receipt.city_id
        if city
        else receipt.city_id
    )

    # Layer 1: Arithmetic audit
    arith_input = ArithmeticReceiptInput(
        items=[
            ArithmeticLineInput(
                item_id=it.id,
                line_number=it.line_number,
                original_product_name=it.original_product_name,
                quantity=Decimal(it.quantity),
                unit=it.unit,
                unit_price_minor=it.unit_price_minor,
                printed_line_total_minor=it.line_total_minor,
                line_discount_minor=it.discount_minor,
                line_tax_minor=it.tax_minor,
                price_basis=it.price_basis,
            )
            for it in items
        ],
        printed_subtotal_minor=receipt.subtotal_minor if receipt.subtotal_minor > 0 else None,
        printed_discount_minor=receipt.discount_total_minor,
        printed_tax_minor=receipt.tax_total_minor,
        printed_additional_charges_minor=receipt.additional_charges_minor,
        printed_grand_total_minor=receipt.grand_total_minor,
        tax_basis=receipt.tax_basis if receipt.tax_basis in {"exclusive", "inclusive", "unknown"} else "exclusive",
    )
    arith_result = run_arithmetic_audit(arith_input).to_dict()

    # Layer 2: Confirmed shelf-price evidences linked to this receipt
    shelf_rows = db.scalars(
        select(ShelfPriceEvidence).where(
            ShelfPriceEvidence.receipt_id == receipt.id,
            ShelfPriceEvidence.household_id == household_id,
        )
    ).all()
    shelf_results: list[dict[str, Any]] = []
    for sh in shelf_rows:
        try:
            comp = json.loads(sh.comparison_result_json or "{}")
            if comp:
                shelf_results.append(comp)
        except json.JSONDecodeError:
            pass

    # Layer 3: Verified notified-price check + Separate PBS statistical benchmark
    notified_results: list[dict[str, Any]] = []
    pbs_results: list[dict[str, Any]] = []
    for it in items:
        notified_results.append(
            check_applicable_notified_price(
                db,
                receipt_item_id=it.id,
                product_name=it.original_product_name,
                canonical_product_id=it.canonical_product_id,
                district=district_name,
                transaction_date=receipt.receipt_date,
                quantity=Decimal(it.quantity),
                unit=it.unit,
                line_total_minor=it.line_total_minor,
            )
        )
        pbs_results.append(
            compare_pbs_benchmark(
                db,
                receipt_item_id=it.id,
                product_name=it.original_product_name,
                canonical_product_id=it.canonical_product_id,
                city_id=receipt.city_id,
                receipt_date=receipt.receipt_date,
                quantity=Decimal(it.quantity),
                unit=it.unit,
                line_total_minor=it.line_total_minor,
            )
        )

    receipt_summary = format_receipt_summary(
        receipt_id=receipt.id,
        store_label=receipt.store_label,
        merchant_branch=receipt.merchant_branch,
        city_id=receipt.city_id,
        receipt_date=receipt.receipt_date.isoformat(),
        receipt_reference=receipt.receipt_reference,
        currency=receipt.currency,
        subtotal_minor=receipt.subtotal_minor,
        discount_total_minor=receipt.discount_total_minor,
        tax_total_minor=receipt.tax_total_minor,
        additional_charges_minor=receipt.additional_charges_minor,
        grand_total_minor=receipt.grand_total_minor,
        lifecycle_status="AUDITED",
        item_count=len(items),
    )

    confirmed_items_out = [
        {
            "id": it.id,
            "line_number": it.line_number,
            "original_product_name": it.original_product_name,
            "brand_name": it.brand_name,
            "canonical_product_id": it.canonical_product_id,
            "quantity": str(Decimal(it.quantity).normalize()),
            "unit": it.unit,
            "unit_price_minor": it.unit_price_minor,
            "line_total_minor": it.line_total_minor,
            "is_grocery": it.is_grocery,
            "match_classification": it.match_classification,
        }
        for it in items
    ]

    report = build_consumer_evidence_report(
        receipt_summary=receipt_summary,
        confirmed_items=confirmed_items_out,
        arithmetic_audit=arith_result,
        shelf_comparisons=shelf_results,
        notified_comparisons=notified_results,
        pbs_benchmarks=pbs_results,
    )

    prev_version = db.scalars(
        select(ReceiptAudit.audit_version)
        .where(ReceiptAudit.receipt_id == receipt.id)
        .order_by(ReceiptAudit.audit_version.desc())
        .limit(1)
    ).first()
    next_version = (prev_version or 0) + 1

    audit = ReceiptAudit(
        receipt_id=receipt.id,
        audit_version=next_version,
        audit_status="completed",
        report_json=json.dumps(report),
        completed_at=utcnow(),
    )
    db.add(audit)
    db.flush()

    for f in arith_result.get("findings", []):
        item_ids = f.get("affected_item_ids") or []
        db.add(
            AuditFinding(
                receipt_audit_id=audit.id,
                optional_receipt_item_id=item_ids[0] if item_ids else None,
                audit_layer="billing_accuracy",
                finding_type=str(f.get("finding_type")),
                observed_amount_minor=f.get("printed_amount_minor"),
                reference_amount_minor=f.get("calculated_amount_minor"),
                difference_minor=f.get("difference_minor"),
                evidence_status="verified_arithmetic",
                user_review_status="pending",
                explanation=str(f.get("explanation")),
            )
        )

    for n in notified_results:
        if n.get("outcome") == "POTENTIAL_NOTIFIED_PRICE_VIOLATION":
            db.add(
                AuditFinding(
                    receipt_audit_id=audit.id,
                    optional_receipt_item_id=n.get("receipt_item_id"),
                    audit_layer="official_price_compliance",
                    finding_type="POTENTIAL_NOTIFIED_PRICE_VIOLATION",
                    observed_amount_minor=n.get("receipt_normalized_unit_price_minor"),
                    reference_amount_minor=n.get("applicable_maximum_unit_price_minor"),
                    difference_minor=n.get("estimated_difference_minor"),
                    evidence_status="verified_official_rule",
                    user_review_status="pending",
                    explanation=str(n.get("explanation")),
                )
            )

    receipt.lifecycle_status = "AUDITED"

    record_household_event(
        db,
        household_id=household_id,
        event_type="RECEIPT_AUDITED",
        entity_type="receipt_audit",
        entity_id=audit.id,
        payload={
            "receipt_id": receipt.id,
            "audit_version": next_version,
            "arithmetic_status": arith_result.get("status"),
        },
        idempotency_key=f"receipt_audited:{receipt.id}:v{next_version}",
    )
    db.commit()

    return {
        "audit_id": audit.id,
        "audit_version": next_version,
        "receipt_id": receipt.id,
        "report": report,
    }


def generate_evidence_report(
    db: Session,
    *,
    household_id: str,
    receipt_id: str,
) -> dict[str, Any]:
    """READ-ONLY tool: returns the latest audited Consumer Evidence Report for a household receipt."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household_id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")

    latest_audit = db.scalar(
        select(ReceiptAudit)
        .where(ReceiptAudit.receipt_id == receipt.id)
        .order_by(ReceiptAudit.audit_version.desc())
        .limit(1)
    )
    if latest_audit is None or not latest_audit.report_json or latest_audit.report_json == "{}":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No completed HaqCheck audit report exists yet for this receipt. Run the audit first.",
        )
    return {
        "audit_id": latest_audit.id,
        "audit_version": latest_audit.audit_version,
        "receipt_id": receipt.id,
        "report": json.loads(latest_audit.report_json),
    }


def prepare_complaint_draft(
    db: Session,
    *,
    household_id: str,
    receipt_id: str,
    language: str = "en",
    user_notes: str | None = None,
) -> dict[str, Any]:
    """WRITE-DRAFT tool: generates and saves a draft-only factual complaint (never submits)."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household_id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")

    report_bundle = generate_evidence_report(db, household_id=household_id, receipt_id=receipt_id)
    draft_data = generate_grounded_complaint_draft(
        evidence_report=report_bundle["report"],
        language=language,
        user_notes=user_notes,
    )

    row = ComplaintDraft(
        household_id=household_id,
        receipt_id=receipt.id,
        receipt_audit_id=report_bundle["audit_id"],
        merchant_name=receipt.store_label,
        merchant_branch=receipt.merchant_branch,
        purchase_date=receipt.receipt_date,
        language=language,
        draft_title=draft_data["draft_title"],
        draft_body=draft_data["draft_body"],
        evidence_summary_json=json.dumps(draft_data["grounded_finding_counts"]),
        submission_status="draft_only",
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    return {
        "id": row.id,
        "receipt_id": receipt.id,
        "receipt_audit_id": row.receipt_audit_id,
        **draft_data,
    }


def link_confirmed_receipt_to_purchase(
    db: Session,
    *,
    household_id: str,
    receipt_id: str,
    purchase_id: str,
) -> dict[str, Any]:
    """WRITE-LINK tool: links a confirmed receipt to an existing purchase (zero double deduction)."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household_id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    return link_receipt_to_existing_purchase(
        db,
        household_id=household_id,
        receipt=receipt,
        purchase_id=purchase_id,
    )


def record_confirmed_receipt_purchase(
    db: Session,
    *,
    household_id: str,
    receipt_id: str,
    idempotency_key: str,
    confirmed_grocery_total_minor: int | None = None,
    excluded_item_ids: set[str] | None = None,
    include_additional_charges: bool = True,
    acknowledge_potential_duplicates: bool = False,
) -> dict[str, Any]:
    """WRITE-PURCHASE tool: requires explicit user confirmation; records purchase & deducts budget."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household_id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    items = db.scalars(
        select(ReceiptItem)
        .where(ReceiptItem.receipt_id == receipt.id)
        .order_by(ReceiptItem.line_number.asc())
    ).all()
    return record_receipt_as_purchase(
        db,
        household_id=household_id,
        receipt=receipt,
        items=items,
        idempotency_key=idempotency_key,
        confirmed_grocery_total_minor=confirmed_grocery_total_minor,
        excluded_item_ids=excluded_item_ids,
        include_additional_charges=include_additional_charges,
        acknowledge_potential_duplicates=acknowledge_potential_duplicates,
    )


def get_purchase_preview_for_receipt(
    db: Session,
    *,
    household_id: str,
    receipt_id: str,
) -> dict[str, Any]:
    """READ-ONLY helper: previews budget impact & duplicate candidates before purchase recording."""
    receipt = db.scalar(
        select(Receipt).where(Receipt.id == receipt_id, Receipt.household_id == household_id)
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    items = db.scalars(
        select(ReceiptItem)
        .where(ReceiptItem.receipt_id == receipt.id)
        .order_by(ReceiptItem.line_number.asc())
    ).all()
    return preview_receipt_purchase_impact(
        db,
        household_id=household_id,
        receipt=receipt,
        items=items,
    )
