"""Receipt-to-purchase linking, budget impact preview, and duplicate purchase prevention.

Rules:
- NEVER deduct household spending during extraction, review, confirmation, or auditing.
- Only explicit user confirmation via record_confirmed_receipt_purchase() creates a Purchase
  and emits PURCHASE_CONFIRMED.
- Supports excluding non-grocery items from the grocery budget total.
- Detects potential duplicate purchases using multiple confirmed fields (date, total, store/items,
  receipt reference) — NEVER treating matching total alone as proof of duplication.
- Linking a receipt to an existing purchase NEVER creates a second budget deduction.
- Conflicting idempotency-key reuse raises HTTP 409 Conflict.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.household import BudgetAdjustment, BudgetCycle
from app.models.operations import Receipt, ReceiptItem
from app.models.planning import Purchase, PurchaseItem, ShoppingPlan, ShoppingPlanVersion
from app.services.events import record_household_event
from app.utils.finance import compute_remaining_budget_minor, minor_to_pkr_str


@dataclass(frozen=True)
class DuplicatePurchaseCandidate:
    purchase_id: str
    purchase_date: str
    confirmed_total_minor: int
    optional_receipt_id: str | None
    match_signals: list[str]
    confidence_note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "purchase_id": self.purchase_id,
            "purchase_date": self.purchase_date,
            "confirmed_total_minor": self.confirmed_total_minor,
            "confirmed_total_pkr": minor_to_pkr_str(self.confirmed_total_minor),
            "optional_receipt_id": self.optional_receipt_id,
            "match_signals": self.match_signals,
            "confidence_note": self.confidence_note,
        }


def _get_active_budget(db: Session, household_id: str) -> BudgetCycle | None:
    return db.scalar(
        select(BudgetCycle)
        .where(BudgetCycle.household_id == household_id, BudgetCycle.status == "active")
        .order_by(BudgetCycle.created_at.desc())
    )


def _compute_cycle_remaining_minor(db: Session, cycle: BudgetCycle) -> int:
    confirmed_adj = (
        db.scalar(
            select(func.coalesce(func.sum(BudgetAdjustment.adjustment_amount_minor), 0)).where(
                BudgetAdjustment.budget_cycle_id == cycle.id,
                BudgetAdjustment.confirmation_status == "confirmed",
            )
        )
        or 0
    )
    confirmed_purchases = (
        db.scalar(
            select(func.coalesce(func.sum(Purchase.confirmed_total_minor), 0)).where(
                Purchase.budget_cycle_id == cycle.id,
                Purchase.confirmation_status == "confirmed",
            )
        )
        or 0
    )
    return compute_remaining_budget_minor(
        cycle.allocated_budget_minor,
        int(confirmed_adj),
        cycle.opening_spending_minor,
        int(confirmed_purchases),
    )


def find_duplicate_purchase_candidates(
    db: Session,
    *,
    household_id: str,
    receipt: Receipt,
    items: list[ReceiptItem],
    proposed_grocery_total_minor: int,
) -> list[DuplicatePurchaseCandidate]:
    """Identify possible duplicate purchases using multi-signal matching (never total alone)."""
    window_start = receipt.receipt_date - timedelta(days=2)
    window_end = receipt.receipt_date + timedelta(days=2)

    recent_purchases = db.scalars(
        select(Purchase)
        .where(
            Purchase.household_id == household_id,
            Purchase.confirmation_status == "confirmed",
            Purchase.purchase_date >= window_start,
            Purchase.purchase_date <= window_end,
        )
        .order_by(Purchase.created_at.desc())
    ).all()

    receipt_product_ids = {it.canonical_product_id for it in items if it.canonical_product_id}
    candidates: list[DuplicatePurchaseCandidate] = []

    for p in recent_purchases:
        signals: list[str] = []
        if p.optional_receipt_id == receipt.id:
            signals.append("already_linked_to_this_receipt")
        if p.purchase_date == receipt.receipt_date:
            signals.append("same_purchase_date")
        if p.confirmed_total_minor in {receipt.grand_total_minor, proposed_grocery_total_minor}:
            signals.append("matching_total_amount")
        if receipt.receipt_reference and receipt.receipt_reference in (p.idempotency_key or ""):
            signals.append("matching_receipt_reference")

        p_items = db.scalars(select(PurchaseItem).where(PurchaseItem.purchase_id == p.id)).all()
        p_product_ids = {pi.canonical_product_id for pi in p_items if pi.canonical_product_id}
        if receipt_product_ids and p_product_ids and (receipt_product_ids & p_product_ids):
            signals.append("overlapping_products")

        # Total alone is NOT sufficient to establish a duplicate; require >= 2 signals or direct link
        if "already_linked_to_this_receipt" in signals or len(signals) >= 2:
            candidates.append(
                DuplicatePurchaseCandidate(
                    purchase_id=p.id,
                    purchase_date=p.purchase_date.isoformat(),
                    confirmed_total_minor=p.confirmed_total_minor,
                    optional_receipt_id=p.optional_receipt_id,
                    match_signals=signals,
                    confidence_note=(
                        "Potential duplicate detected across multiple fields. Review carefully before recording "
                        "a new purchase or link this receipt to the existing purchase instead."
                    ),
                )
            )

    return candidates


def preview_receipt_purchase_impact(
    db: Session,
    *,
    household_id: str,
    receipt: Receipt,
    items: list[ReceiptItem],
    excluded_item_ids: set[str] | None = None,
    include_additional_charges: bool = True,
    override_grocery_total_minor: int | None = None,
) -> dict[str, Any]:
    """Preview grocery spending and remaining budget before explicit user confirmation."""
    excluded = excluded_item_ids or set()
    grocery_items = [it for it in items if it.is_grocery and it.id not in excluded]
    non_grocery_items = [it for it in items if not it.is_grocery or it.id in excluded]

    non_grocery_minor = sum(it.line_total_minor for it in non_grocery_items)
    if override_grocery_total_minor is not None:
        confirmed_grocery_minor = override_grocery_total_minor
    elif not non_grocery_items and include_additional_charges:
        # Use actual printed receipt grand total (never silently replace with expected calculated total!)
        confirmed_grocery_minor = receipt.grand_total_minor
    else:
        base = max(0, receipt.grand_total_minor - non_grocery_minor)
        if not include_additional_charges:
            base = max(0, base - receipt.additional_charges_minor)
        confirmed_grocery_minor = base

    cycle = _get_active_budget(db, household_id)
    current_remaining = _compute_cycle_remaining_minor(db, cycle) if cycle else None
    projected_remaining = (
        current_remaining - confirmed_grocery_minor
        if current_remaining is not None
        else None
    )

    duplicates = find_duplicate_purchase_candidates(
        db,
        household_id=household_id,
        receipt=receipt,
        items=items,
        proposed_grocery_total_minor=confirmed_grocery_minor,
    )

    return {
        "receipt_id": receipt.id,
        "already_linked_purchase_id": receipt.linked_purchase_id,
        "receipt_grand_total_minor": receipt.grand_total_minor,
        "receipt_grand_total_pkr": minor_to_pkr_str(receipt.grand_total_minor),
        "confirmed_grocery_spending_minor": confirmed_grocery_minor,
        "confirmed_grocery_spending_pkr": minor_to_pkr_str(confirmed_grocery_minor),
        "excluded_non_grocery_minor": non_grocery_minor,
        "excluded_non_grocery_pkr": minor_to_pkr_str(non_grocery_minor),
        "excluded_item_count": len(non_grocery_items),
        "included_grocery_item_count": len(grocery_items),
        "additional_charges_minor": receipt.additional_charges_minor,
        "additional_charges_pkr": minor_to_pkr_str(receipt.additional_charges_minor),
        "active_budget_cycle_id": cycle.id if cycle else None,
        "current_remaining_budget_minor": current_remaining,
        "current_remaining_budget_pkr": (
            minor_to_pkr_str(current_remaining) if current_remaining is not None else None
        ),
        "projected_remaining_budget_minor": projected_remaining,
        "projected_remaining_budget_pkr": (
            minor_to_pkr_str(projected_remaining) if projected_remaining is not None else None
        ),
        "duplicate_candidates": [d.to_dict() for d in duplicates],
    }


def record_receipt_as_purchase(
    db: Session,
    *,
    household_id: str,
    receipt: Receipt,
    items: list[ReceiptItem],
    idempotency_key: str,
    confirmed_grocery_total_minor: int | None = None,
    excluded_item_ids: set[str] | None = None,
    include_additional_charges: bool = True,
    acknowledge_potential_duplicates: bool = False,
) -> dict[str, Any]:
    """Explicitly record a confirmed receipt as a household grocery purchase with idempotency & 409 conflict guard."""
    if receipt.lifecycle_status not in {"CONFIRMED", "AUDITED"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Receipt must be reviewed and confirmed before recording it as a household purchase.",
        )

    preview = preview_receipt_purchase_impact(
        db,
        household_id=household_id,
        receipt=receipt,
        items=items,
        excluded_item_ids=excluded_item_ids,
        include_additional_charges=include_additional_charges,
        override_grocery_total_minor=confirmed_grocery_total_minor,
    )
    target_minor = int(preview["confirmed_grocery_spending_minor"])

    # Check idempotency key first (exact canonical payload comparison -> 409 on conflict!)
    existing_by_key = db.scalar(
        select(Purchase).where(
            Purchase.household_id == household_id,
            Purchase.idempotency_key == idempotency_key,
        )
    )
    if existing_by_key is not None:
        if (
            existing_by_key.confirmed_total_minor != target_minor
            or existing_by_key.optional_receipt_id != receipt.id
            or existing_by_key.purchase_date != receipt.receipt_date
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Idempotency key '{idempotency_key}' was already used with conflicting purchase details."
                ),
            )
        cycle = _get_active_budget(db, household_id)
        remaining = _compute_cycle_remaining_minor(db, cycle) if cycle else None
        return {
            "purchase_id": existing_by_key.id,
            "receipt_id": receipt.id,
            "confirmed_total_minor": existing_by_key.confirmed_total_minor,
            "confirmed_total_pkr": minor_to_pkr_str(existing_by_key.confirmed_total_minor),
            "duplicate_prevented": True,
            "remaining_budget_minor": remaining,
            "remaining_budget_pkr": minor_to_pkr_str(remaining) if remaining is not None else None,
            "plan_review_requested": False,
        }

    # Prevent double deduction if receipt is already linked to a purchase
    if receipt.linked_purchase_id is not None:
        linked = db.get(Purchase, receipt.linked_purchase_id)
        if linked is not None and linked.household_id == household_id:
            cycle = _get_active_budget(db, household_id)
            remaining = _compute_cycle_remaining_minor(db, cycle) if cycle else None
            return {
                "purchase_id": linked.id,
                "receipt_id": receipt.id,
                "confirmed_total_minor": linked.confirmed_total_minor,
                "confirmed_total_pkr": minor_to_pkr_str(linked.confirmed_total_minor),
                "duplicate_prevented": True,
                "remaining_budget_minor": remaining,
                "remaining_budget_pkr": minor_to_pkr_str(remaining) if remaining is not None else None,
                "plan_review_requested": False,
            }

    if preview["duplicate_candidates"] and not acknowledge_potential_duplicates:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Potential duplicate purchase detected. Review the matching purchase and either link this "
                "receipt to it or explicitly acknowledge recording a separate purchase."
            ),
        )

    cycle = _get_active_budget(db, household_id)
    if cycle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active budget cycle found. Create a budget in Rashan Rescue before recording purchases.",
        )

    excluded = excluded_item_ids or set()
    included_items = [it for it in items if it.is_grocery and it.id not in excluded]

    purchase = Purchase(
        household_id=household_id,
        budget_cycle_id=cycle.id,
        optional_receipt_id=receipt.id,
        optional_store_id=receipt.optional_store_id,
        purchase_date=receipt.receipt_date,
        confirmed_total_minor=target_minor,
        confirmation_status="confirmed",
        idempotency_key=idempotency_key,
    )
    db.add(purchase)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Concurrent purchase confirmation conflict for idempotency key '{idempotency_key}'.",
        ) from exc

    for it in included_items:
        db.add(
            PurchaseItem(
                purchase_id=purchase.id,
                canonical_product_id=it.canonical_product_id,
                optional_product_variant_id=it.optional_product_variant_id,
                quantity=Decimal(it.quantity),
                unit=it.unit,
                actual_cost_minor=it.line_total_minor,
            )
        )

    receipt.linked_purchase_id = purchase.id

    record_household_event(
        db,
        household_id=household_id,
        event_type="PURCHASE_CONFIRMED",
        entity_type="purchase",
        entity_id=purchase.id,
        payload={
            "budget_cycle_id": cycle.id,
            "receipt_id": receipt.id,
            "confirmed_total_minor": purchase.confirmed_total_minor,
        },
        idempotency_key=f"purchase_confirmed:{idempotency_key}",
    )

    record_household_event(
        db,
        household_id=household_id,
        event_type="RECEIPT_LINKED_TO_PURCHASE",
        entity_type="receipt",
        entity_id=receipt.id,
        payload={"purchase_id": purchase.id, "mode": "recorded_new_purchase"},
        idempotency_key=f"receipt_linked:{receipt.id}:{purchase.id}",
    )

    # Check if an approved shopping plan's affordability is now impacted -> emit PLAN_REVIEW_REQUESTED only
    remaining_after = _compute_cycle_remaining_minor(db, cycle)
    plan_review_requested = False
    active_plan = db.scalar(
        select(ShoppingPlan)
        .where(
            ShoppingPlan.household_id == household_id,
            ShoppingPlan.budget_cycle_id == cycle.id,
            ShoppingPlan.plan_status == "approved",
        )
        .order_by(ShoppingPlan.updated_at.desc())
    )
    if active_plan and active_plan.active_version_id:
        ver = db.get(ShoppingPlanVersion, active_plan.active_version_id)
        if ver and remaining_after < (ver.estimated_total_minor + ver.estimated_additional_cost_minor):
            record_household_event(
                db,
                household_id=household_id,
                event_type="PLAN_REVIEW_REQUESTED",
                entity_type="shopping_plan",
                entity_id=active_plan.id,
                payload={
                    "trigger": "receipt_purchase_confirmed",
                    "purchase_id": purchase.id,
                    "remaining_budget_minor": remaining_after,
                    "plan_estimated_total_minor": ver.estimated_total_minor + ver.estimated_additional_cost_minor,
                },
                idempotency_key=f"plan_review:{active_plan.id}:{purchase.id}",
            )
            plan_review_requested = True

    db.commit()
    return {
        "purchase_id": purchase.id,
        "receipt_id": receipt.id,
        "confirmed_total_minor": purchase.confirmed_total_minor,
        "confirmed_total_pkr": minor_to_pkr_str(purchase.confirmed_total_minor),
        "duplicate_prevented": False,
        "remaining_budget_minor": remaining_after,
        "remaining_budget_pkr": minor_to_pkr_str(remaining_after),
        "plan_review_requested": plan_review_requested,
    }


def link_receipt_to_existing_purchase(
    db: Session,
    *,
    household_id: str,
    receipt: Receipt,
    purchase_id: str,
) -> dict[str, Any]:
    """Link a confirmed receipt to an existing confirmed purchase WITHOUT deducting budget again."""
    purchase = db.scalar(
        select(Purchase).where(
            Purchase.id == purchase_id,
            Purchase.household_id == household_id,
        )
    )
    if purchase is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target purchase not found in your household.",
        )

    receipt.linked_purchase_id = purchase.id
    if purchase.optional_receipt_id is None:
        purchase.optional_receipt_id = receipt.id

    record_household_event(
        db,
        household_id=household_id,
        event_type="RECEIPT_LINKED_TO_PURCHASE",
        entity_type="receipt",
        entity_id=receipt.id,
        payload={"purchase_id": purchase.id, "mode": "linked_existing_purchase"},
        idempotency_key=f"receipt_linked:{receipt.id}:{purchase.id}",
    )
    db.commit()

    cycle = _get_active_budget(db, household_id)
    remaining = _compute_cycle_remaining_minor(db, cycle) if cycle else None
    return {
        "receipt_id": receipt.id,
        "linked_purchase_id": purchase.id,
        "additional_budget_deduction_minor": 0,
        "remaining_budget_minor": remaining,
        "remaining_budget_pkr": minor_to_pkr_str(remaining) if remaining is not None else None,
    }
