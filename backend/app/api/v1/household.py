"""Session-scoped private household, budget, pantry, requirements, quotations, receipts, plans, purchases, and events endpoints."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import City, PrivateShopLabel
from app.models.household import (
    BudgetAdjustment,
    BudgetCycle,
    ConsentRecord,
    Household,
    HouseholdPreference,
)
from app.models.operations import (
    AuditFinding,
    GroceryRequirement,
    PantryItem,
    Quotation,
    QuotationItem,
    Receipt,
    ReceiptAudit,
    ReceiptItem,
)
from app.models.planning import (
    HouseholdEvent,
    Purchase,
    PurchaseItem,
    ShoppingPlan,
    ShoppingPlanVersion,
)
from app.models.pricing import PriceObservation
from app.schemas.phase3 import (
    BudgetAdjustmentCreate,
    BudgetCreate,
    BudgetOut,
    HouseholdEventOut,
    HouseholdOut,
    HouseholdUpdate,
    PantryCreate,
    PantryOut,
    PantryUpdate,
    PlanOut,
    PurchaseCreate,
    PurchaseOut,
    QuotationCreate,
    QuotationItemOut,
    QuotationOut,
    ReceiptCreate,
    ReceiptItemOut,
    ReceiptOut,
    RequirementCreate,
    RequirementOut,
    RequirementUpdate,
)
from app.security.session import get_current_household, get_db
from app.services.adaptive.event_processor import process_pending_events_for_household
from app.services.events import record_household_event
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConversionError, UnitConverter
from app.utils.finance import (
    FinancialValidationError,
    compute_daily_allowance_minor,
    compute_normalized_unit_price,
    compute_remaining_budget_minor,
    karachi_today,
    minor_to_pkr_str,
)

router = APIRouter(tags=["household"])
_converter = UnitConverter()
_normalizer = ProductNormalizer(_converter)
_matcher = ProductMatcher(_normalizer)


def _build_budget_out(db: Session, cycle: BudgetCycle) -> BudgetOut:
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
    remaining = compute_remaining_budget_minor(
        cycle.allocated_budget_minor,
        int(confirmed_adj),
        cycle.opening_spending_minor,
        int(confirmed_purchases),
    )
    today = karachi_today()
    days_remaining = max(0, (cycle.reset_date - today).days)
    daily_minor = compute_daily_allowance_minor(remaining, days_remaining)
    return BudgetOut(
        id=cycle.id,
        cycle_start_date=cycle.cycle_start_date,
        reset_date=cycle.reset_date,
        allocated_budget_minor=cycle.allocated_budget_minor,
        opening_spending_minor=cycle.opening_spending_minor,
        confirmed_adjustments_minor=int(confirmed_adj),
        confirmed_purchases_minor=int(confirmed_purchases),
        remaining_budget_minor=remaining,
        remaining_budget_pkr=minor_to_pkr_str(remaining),
        days_remaining=days_remaining,
        daily_allowance_minor=daily_minor,
        daily_allowance_pkr=minor_to_pkr_str(daily_minor) if daily_minor is not None else None,
        is_overspent=remaining < 0,
        currency=cycle.currency,
        status=cycle.status,
    )


def _get_active_budget(db: Session, household_id: str) -> BudgetCycle | None:
    return db.scalar(
        select(BudgetCycle)
        .where(
            BudgetCycle.household_id == household_id,
            BudgetCycle.status == "active",
        )
        .order_by(BudgetCycle.created_at.desc())
    )


# --- Household ---


@router.get("/household", response_model=HouseholdOut)
def get_household(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    pref = db.get(HouseholdPreference, household.id)
    if pref is None:
        pref = HouseholdPreference(household_id=household.id)
        db.add(pref)
        db.commit()
    return HouseholdOut(
        id=household.id,
        household_label=household.household_label,
        city_id=household.city_id,
        household_size=household.household_size,
        preferred_language=household.preferred_language,
        preferred_currency=household.preferred_currency,
        maximum_stores=pref.maximum_stores,
        allow_substitutions=pref.allow_substitutions,
        estimated_travel_cost_minor=pref.estimated_travel_cost_minor,
        estimated_delivery_cost_minor=pref.estimated_delivery_cost_minor,
        shopping_frequency=pref.shopping_frequency,
    )


@router.put("/household", response_model=HouseholdOut)
def update_household(
    payload: HouseholdUpdate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    if payload.city_id is not None and not db.get(City, payload.city_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown city_id '{payload.city_id}'.",
        )
    if payload.household_label is not None:
        household.household_label = payload.household_label
    if payload.city_id is not None:
        household.city_id = payload.city_id
    if payload.household_size is not None:
        household.household_size = payload.household_size
    if payload.preferred_language is not None:
        household.preferred_language = payload.preferred_language

    pref = db.get(HouseholdPreference, household.id)
    if pref is None:
        pref = HouseholdPreference(household_id=household.id)
        db.add(pref)

    if payload.maximum_stores is not None:
        pref.maximum_stores = payload.maximum_stores
    if payload.allow_substitutions is not None:
        pref.allow_substitutions = payload.allow_substitutions
    if payload.estimated_travel_cost_minor is not None:
        pref.estimated_travel_cost_minor = payload.estimated_travel_cost_minor
    if payload.estimated_delivery_cost_minor is not None:
        pref.estimated_delivery_cost_minor = payload.estimated_delivery_cost_minor
    if payload.shopping_frequency is not None:
        pref.shopping_frequency = payload.shopping_frequency

    db.commit()
    db.refresh(household)
    db.refresh(pref)
    return HouseholdOut(
        id=household.id,
        household_label=household.household_label,
        city_id=household.city_id,
        household_size=household.household_size,
        preferred_language=household.preferred_language,
        preferred_currency=household.preferred_currency,
        maximum_stores=pref.maximum_stores,
        allow_substitutions=pref.allow_substitutions,
        estimated_travel_cost_minor=pref.estimated_travel_cost_minor,
        estimated_delivery_cost_minor=pref.estimated_delivery_cost_minor,
        shopping_frequency=pref.shopping_frequency,
    )


# --- Budget ---


@router.get("/budget", response_model=BudgetOut | None)
def get_active_budget(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> BudgetOut | None:
    cycle = _get_active_budget(db, household.id)
    if not cycle:
        return None
    return _build_budget_out(db, cycle)


@router.post("/budget", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
def create_budget_cycle(
    payload: BudgetCreate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> BudgetOut:
    # Close any prior active budget cycles to prevent overlapping active cycles
    existing_active = db.scalars(
        select(BudgetCycle).where(
            BudgetCycle.household_id == household.id,
            BudgetCycle.status == "active",
        )
    ).all()
    for prev in existing_active:
        prev.status = "closed"

    cycle = BudgetCycle(
        household_id=household.id,
        cycle_start_date=payload.cycle_start_date or karachi_today(),
        reset_date=payload.reset_date,
        allocated_budget_minor=payload.allocated_budget_minor,
        opening_spending_minor=payload.opening_spending_minor,
        currency=household.preferred_currency,
        status="active",
    )
    db.add(cycle)
    db.flush()

    record_household_event(
        db,
        household_id=household.id,
        event_type="BUDGET_CREATED",
        entity_type="budget_cycle",
        entity_id=cycle.id,
        payload={
            "allocated_budget_minor": cycle.allocated_budget_minor,
            "opening_spending_minor": cycle.opening_spending_minor,
            "reset_date": str(cycle.reset_date),
        },
        idempotency_key=f"budget_created:{cycle.id}",
    )
    db.commit()
    db.refresh(cycle)
    return _build_budget_out(db, cycle)


@router.post(
    "/budget/adjustments",
    response_model=BudgetOut,
    status_code=status.HTTP_201_CREATED,
)
def add_budget_adjustment(
    payload: BudgetAdjustmentCreate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> BudgetOut:
    cycle = _get_active_budget(db, household.id)
    if not cycle:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active budget cycle found. Create a budget first.",
        )

    adj = BudgetAdjustment(
        budget_cycle_id=cycle.id,
        adjustment_amount_minor=payload.adjustment_amount_minor,
        adjustment_reason=payload.adjustment_reason,
        confirmation_status=payload.confirmation_status,
    )
    db.add(adj)
    db.flush()

    idemp = payload.idempotency_key or f"budget_adj:{adj.id}"
    record_household_event(
        db,
        household_id=household.id,
        event_type="BUDGET_ADJUSTED",
        entity_type="budget_adjustment",
        entity_id=adj.id,
        payload={
            "budget_cycle_id": cycle.id,
            "adjustment_amount_minor": adj.adjustment_amount_minor,
            "confirmation_status": adj.confirmation_status,
        },
        idempotency_key=idemp,
    )
    db.commit()
    process_pending_events_for_household(db, household_id=household.id)
    return _build_budget_out(db, cycle)


# --- Pantry ---


@router.get("/pantry", response_model=list[PantryOut])
def list_pantry(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[PantryOut]:
    rows = db.scalars(
        select(PantryItem)
        .where(PantryItem.household_id == household.id)
        .order_by(PantryItem.last_confirmed_at.desc())
    ).all()
    return [
        PantryOut(
            id=r.id,
            original_product_name=r.original_product_name,
            canonical_product_id=r.canonical_product_id,
            available_quantity=str(r.available_quantity),
            unit=r.unit,
            normalized_quantity=str(r.normalized_quantity) if r.normalized_quantity is not None else None,
            normalized_unit=r.normalized_unit,
            optional_expiry_date=r.optional_expiry_date,
            notes=r.notes,
        )
        for r in rows
    ]


@router.post("/pantry", response_model=PantryOut, status_code=status.HTTP_201_CREATED)
def create_pantry_item(
    payload: PantryCreate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> PantryOut:
    norm_qty: Decimal | None = None
    norm_unit: str | None = None
    if payload.available_quantity > 0:
        try:
            conv = _converter.to_canonical(payload.available_quantity, payload.unit)
            norm_qty = conv.normalized_quantity
            norm_unit = conv.normalized_unit
        except UnitConversionError:
            pass

    match_res = _matcher.match(db, payload.original_product_name)
    canonical_id = (
        match_res.candidate_product_ids[0]
        if match_res.candidate_product_ids
        and match_res.match_classification in {"EXACT_VARIANT", "COMPARABLE_COMMODITY"}
        else None
    )

    item = PantryItem(
        household_id=household.id,
        canonical_product_id=canonical_id,
        original_product_name=payload.original_product_name.strip(),
        available_quantity=payload.available_quantity,
        unit=payload.unit.strip(),
        normalized_quantity=norm_qty,
        normalized_unit=norm_unit,
        optional_expiry_date=payload.optional_expiry_date,
        notes=payload.notes,
    )
    db.add(item)
    db.flush()

    record_household_event(
        db,
        household_id=household.id,
        event_type="PANTRY_UPDATED",
        entity_type="pantry_item",
        entity_id=item.id,
        payload={"action": "created", "product": item.original_product_name},
        idempotency_key=f"pantry_create:{item.id}",
    )
    db.commit()
    db.refresh(item)
    return PantryOut(
        id=item.id,
        original_product_name=item.original_product_name,
        canonical_product_id=item.canonical_product_id,
        available_quantity=str(item.available_quantity),
        unit=item.unit,
        normalized_quantity=str(item.normalized_quantity) if item.normalized_quantity is not None else None,
        normalized_unit=item.normalized_unit,
        optional_expiry_date=item.optional_expiry_date,
        notes=item.notes,
    )


@router.patch("/pantry/{item_id}", response_model=PantryOut)
def update_pantry_item(
    item_id: str,
    payload: PantryUpdate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> PantryOut:
    item = db.scalar(
        select(PantryItem).where(
            PantryItem.id == item_id,
            PantryItem.household_id == household.id,
        )
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pantry item not found.")

    if payload.original_product_name is not None:
        item.original_product_name = payload.original_product_name.strip()
    if payload.available_quantity is not None:
        item.available_quantity = payload.available_quantity
    if payload.unit is not None:
        item.unit = payload.unit.strip()
    if payload.optional_expiry_date is not None:
        item.optional_expiry_date = payload.optional_expiry_date
    if payload.notes is not None:
        item.notes = payload.notes

    if item.available_quantity > 0:
        try:
            conv = _converter.to_canonical(item.available_quantity, item.unit)
            item.normalized_quantity = conv.normalized_quantity
            item.normalized_unit = conv.normalized_unit
        except UnitConversionError:
            item.normalized_quantity = None
            item.normalized_unit = None

    record_household_event(
        db,
        household_id=household.id,
        event_type="PANTRY_UPDATED",
        entity_type="pantry_item",
        entity_id=item.id,
        payload={"action": "updated", "quantity": str(item.available_quantity)},
        idempotency_key=f"pantry_update:{item.id}:{uuid.uuid4().hex[:8]}",
    )
    db.commit()
    db.refresh(item)
    return PantryOut(
        id=item.id,
        original_product_name=item.original_product_name,
        canonical_product_id=item.canonical_product_id,
        available_quantity=str(item.available_quantity),
        unit=item.unit,
        normalized_quantity=str(item.normalized_quantity) if item.normalized_quantity is not None else None,
        normalized_unit=item.normalized_unit,
        optional_expiry_date=item.optional_expiry_date,
        notes=item.notes,
    )


@router.delete(
    "/pantry/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_pantry_item(
    item_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> Response:
    item = db.scalar(
        select(PantryItem).where(
            PantryItem.id == item_id,
            PantryItem.household_id == household.id,
        )
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pantry item not found.")
    db.delete(item)
    record_household_event(
        db,
        household_id=household.id,
        event_type="PANTRY_UPDATED",
        entity_type="pantry_item",
        entity_id=item_id,
        payload={"action": "deleted"},
        idempotency_key=f"pantry_delete:{item_id}",
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Grocery Requirements ---


@router.get("/requirements", response_model=list[RequirementOut])
def list_requirements(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[RequirementOut]:
    rows = db.scalars(
        select(GroceryRequirement).where(
            GroceryRequirement.household_id == household.id
        )
    ).all()
    return [
        RequirementOut(
            id=r.id,
            original_product_name=r.original_product_name,
            canonical_product_id=r.canonical_product_id,
            required_quantity=str(r.required_quantity),
            unit=r.unit,
            priority=r.priority,
            substitution_allowed=r.substitution_allowed,
            confirmation_status=r.confirmation_status,
        )
        for r in rows
    ]


@router.post("/requirements", response_model=RequirementOut, status_code=status.HTTP_201_CREATED)
def create_requirement(
    payload: RequirementCreate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> RequirementOut:
    active_cycle = _get_active_budget(db, household.id)
    match_res = _matcher.match(db, payload.original_product_name)
    canonical_id = (
        match_res.candidate_product_ids[0]
        if match_res.candidate_product_ids
        and match_res.match_classification in {"EXACT_VARIANT", "COMPARABLE_COMMODITY"}
        else None
    )

    row = GroceryRequirement(
        household_id=household.id,
        budget_cycle_id=active_cycle.id if active_cycle else None,
        canonical_product_id=canonical_id,
        original_product_name=payload.original_product_name.strip(),
        required_quantity=payload.required_quantity,
        unit=payload.unit.strip(),
        priority=payload.priority,
        substitution_allowed=payload.substitution_allowed,
        confirmation_status=payload.confirmation_status,
    )
    db.add(row)
    db.flush()

    record_household_event(
        db,
        household_id=household.id,
        event_type="REQUIREMENT_UPDATED",
        entity_type="grocery_requirement",
        entity_id=row.id,
        payload={"action": "created", "product": row.original_product_name},
        idempotency_key=f"req_create:{row.id}",
    )
    db.commit()
    db.refresh(row)
    return RequirementOut(
        id=row.id,
        original_product_name=row.original_product_name,
        canonical_product_id=row.canonical_product_id,
        required_quantity=str(row.required_quantity),
        unit=row.unit,
        priority=row.priority,
        substitution_allowed=row.substitution_allowed,
        confirmation_status=row.confirmation_status,
    )


@router.patch("/requirements/{req_id}", response_model=RequirementOut)
def update_requirement(
    req_id: str,
    payload: RequirementUpdate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> RequirementOut:
    row = db.scalar(
        select(GroceryRequirement).where(
            GroceryRequirement.id == req_id,
            GroceryRequirement.household_id == household.id,
        )
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")

    if payload.original_product_name is not None:
        row.original_product_name = payload.original_product_name.strip()
    if payload.required_quantity is not None:
        row.required_quantity = payload.required_quantity
    if payload.unit is not None:
        row.unit = payload.unit.strip()
    if payload.priority is not None:
        row.priority = payload.priority
    if payload.substitution_allowed is not None:
        row.substitution_allowed = payload.substitution_allowed
    if payload.confirmation_status is not None:
        row.confirmation_status = payload.confirmation_status

    record_household_event(
        db,
        household_id=household.id,
        event_type="REQUIREMENT_UPDATED",
        entity_type="grocery_requirement",
        entity_id=row.id,
        payload={"action": "updated"},
        idempotency_key=f"req_update:{row.id}:{uuid.uuid4().hex[:8]}",
    )
    db.commit()
    db.refresh(row)
    return RequirementOut(
        id=row.id,
        original_product_name=row.original_product_name,
        canonical_product_id=row.canonical_product_id,
        required_quantity=str(row.required_quantity),
        unit=row.unit,
        priority=row.priority,
        substitution_allowed=row.substitution_allowed,
        confirmation_status=row.confirmation_status,
    )


@router.delete(
    "/requirements/{req_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_requirement(
    req_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> Response:
    row = db.scalar(
        select(GroceryRequirement).where(
            GroceryRequirement.id == req_id,
            GroceryRequirement.household_id == household.id,
        )
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    db.delete(row)
    record_household_event(
        db,
        household_id=household.id,
        event_type="REQUIREMENT_UPDATED",
        entity_type="grocery_requirement",
        entity_id=req_id,
        payload={"action": "deleted"},
        idempotency_key=f"req_delete:{req_id}",
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Receipts (NEVER automatically creates confirmed purchase!) ---


def _serialize_receipt(db: Session, r: Receipt) -> ReceiptOut:
    items = db.scalars(
        select(ReceiptItem).where(ReceiptItem.receipt_id == r.id)
    ).all()
    computed_grand = r.subtotal_minor - r.discount_total_minor + r.tax_total_minor
    return ReceiptOut(
        id=r.id,
        store_label=r.store_label,
        city_id=r.city_id,
        receipt_date=r.receipt_date,
        currency=r.currency,
        subtotal_minor=r.subtotal_minor,
        discount_total_minor=r.discount_total_minor,
        tax_total_minor=r.tax_total_minor,
        grand_total_minor=r.grand_total_minor,
        computed_grand_total_minor=computed_grand,
        discrepancy_minor=r.grand_total_minor - computed_grand,
        extraction_status=r.extraction_status,
        confirmation_status=r.confirmation_status,
        items=[
            ReceiptItemOut(
                id=it.id,
                original_product_name=it.original_product_name,
                quantity=str(it.quantity),
                unit=it.unit,
                unit_price_minor=it.unit_price_minor,
                line_total_minor=it.line_total_minor,
                discount_minor=it.discount_minor,
                tax_minor=it.tax_minor,
                match_classification=it.match_classification,
            )
            for it in items
        ],
    )


@router.get("/receipts", response_model=list[ReceiptOut])
def list_receipts(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[ReceiptOut]:
    rows = db.scalars(
        select(Receipt)
        .where(Receipt.household_id == household.id)
        .order_by(Receipt.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [_serialize_receipt(db, r) for r in rows]


@router.post("/receipts", response_model=ReceiptOut, status_code=status.HTTP_201_CREATED)
def create_receipt(
    payload: ReceiptCreate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> ReceiptOut:
    if not db.get(City, payload.city_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown city_id '{payload.city_id}'.",
        )

    subtotal_minor = sum(it.line_total_minor for it in payload.items)
    discount_total_minor = sum(it.discount_minor for it in payload.items)
    tax_total_minor = sum(it.tax_minor for it in payload.items)

    receipt = Receipt(
        household_id=household.id,
        store_label=payload.store_label.strip(),
        city_id=payload.city_id,
        receipt_date=payload.receipt_date,
        currency=household.preferred_currency,
        subtotal_minor=subtotal_minor,
        discount_total_minor=discount_total_minor,
        tax_total_minor=tax_total_minor,
        grand_total_minor=payload.grand_total_minor,
        extraction_status="manual",
        confirmation_status="confirmed",
    )
    db.add(receipt)
    db.flush()

    audit = ReceiptAudit(receipt_id=receipt.id, audit_version=1, audit_status="completed")
    db.add(audit)
    db.flush()

    for it in payload.items:
        match_res = _matcher.match(db, it.original_product_name)
        canonical_id = (
            match_res.candidate_product_ids[0]
            if match_res.candidate_product_ids
            and match_res.match_classification in {"EXACT_VARIANT", "COMPARABLE_COMMODITY"}
            else None
        )
        rec_item = ReceiptItem(
            receipt_id=receipt.id,
            original_product_name=it.original_product_name.strip(),
            canonical_product_id=canonical_id,
            quantity=it.quantity,
            unit=it.unit.strip(),
            unit_price_minor=it.unit_price_minor,
            line_total_minor=it.line_total_minor,
            discount_minor=it.discount_minor,
            tax_minor=it.tax_minor,
            match_classification=match_res.match_classification,
            confirmation_status="confirmed",
        )
        db.add(rec_item)
        db.flush()

        expected_line = int((it.quantity * Decimal(it.unit_price_minor)).to_integral_value())
        if expected_line != it.line_total_minor:
            db.add(
                AuditFinding(
                    receipt_audit_id=audit.id,
                    optional_receipt_item_id=rec_item.id,
                    audit_layer="billing_accuracy",
                    finding_type="line_total_mismatch",
                    observed_amount_minor=it.line_total_minor,
                    reference_amount_minor=expected_line,
                    difference_minor=it.line_total_minor - expected_line,
                    explanation="Entered line total differs from quantity x unit price.",
                )
            )

    computed_grand = subtotal_minor - discount_total_minor + tax_total_minor
    if computed_grand != payload.grand_total_minor:
        db.add(
            AuditFinding(
                receipt_audit_id=audit.id,
                audit_layer="billing_accuracy",
                finding_type="grand_total_mismatch",
                observed_amount_minor=payload.grand_total_minor,
                reference_amount_minor=computed_grand,
                difference_minor=payload.grand_total_minor - computed_grand,
                explanation="Printed grand total differs from computed subtotal - discounts + tax.",
            )
        )

    db.commit()
    return _serialize_receipt(db, receipt)


@router.get("/receipts/{receipt_id}", response_model=ReceiptOut)
def get_receipt(
    receipt_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> ReceiptOut:
    r = db.scalar(
        select(Receipt).where(
            Receipt.id == receipt_id,
            Receipt.household_id == household.id,
        )
    )
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")
    return _serialize_receipt(db, r)


# --- Shopping Plans (read-only list/get in Phase 3; optimization in Phase 7) ---


@router.get("/plans", response_model=list[PlanOut])
def list_plans(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[PlanOut]:
    rows = db.scalars(
        select(ShoppingPlan)
        .where(ShoppingPlan.household_id == household.id)
        .order_by(ShoppingPlan.created_at.desc())
    ).all()
    out: list[PlanOut] = []
    for p in rows:
        cnt = (
            db.scalar(
                select(func.count())
                .select_from(ShoppingPlanVersion)
                .where(ShoppingPlanVersion.shopping_plan_id == p.id)
            )
            or 0
        )
        out.append(
            PlanOut(
                id=p.id,
                budget_cycle_id=p.budget_cycle_id,
                plan_status=p.plan_status,
                active_version_id=p.active_version_id,
                versions_count=int(cnt),
            )
        )
    return out


@router.get("/plans/{plan_id}", response_model=PlanOut)
def get_plan(
    plan_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> PlanOut:
    p = db.scalar(
        select(ShoppingPlan).where(
            ShoppingPlan.id == plan_id,
            ShoppingPlan.household_id == household.id,
        )
    )
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopping plan not found.")
    cnt = (
        db.scalar(
            select(func.count())
            .select_from(ShoppingPlanVersion)
            .where(ShoppingPlanVersion.shopping_plan_id == p.id)
        )
        or 0
    )
    return PlanOut(
        id=p.id,
        budget_cycle_id=p.budget_cycle_id,
        plan_status=p.plan_status,
        active_version_id=p.active_version_id,
        versions_count=int(cnt),
    )


# --- Confirmed Purchases (with idempotency protection) ---


@router.get("/purchases", response_model=list[PurchaseOut])
def list_purchases(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[PurchaseOut]:
    rows = db.scalars(
        select(Purchase)
        .where(Purchase.household_id == household.id)
        .order_by(Purchase.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        PurchaseOut(
            id=p.id,
            budget_cycle_id=p.budget_cycle_id,
            optional_receipt_id=p.optional_receipt_id,
            purchase_date=p.purchase_date,
            confirmed_total_minor=p.confirmed_total_minor,
            confirmed_total_pkr=minor_to_pkr_str(p.confirmed_total_minor),
            confirmation_status=p.confirmation_status,
            idempotency_key=p.idempotency_key,
            duplicate_prevented=False,
        )
        for p in rows
    ]


@router.post("/purchases", response_model=PurchaseOut, status_code=status.HTTP_201_CREATED)
def confirm_purchase(
    payload: PurchaseCreate,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> PurchaseOut:
    existing = db.scalar(
        select(Purchase).where(
            Purchase.household_id == household.id,
            Purchase.idempotency_key == payload.idempotency_key,
        )
    )
    if existing:
        existing_items = db.scalars(
            select(PurchaseItem).where(PurchaseItem.purchase_id == existing.id)
        ).all()
        existing_sig = sorted(
            (
                it.canonical_product_id or "",
                Decimal(str(it.quantity)).normalize(),
                it.unit.strip().lower(),
                int(it.actual_cost_minor),
            )
            for it in existing_items
        )
        incoming_sig = sorted(
            (
                it.canonical_product_id or "",
                Decimal(str(it.quantity)).normalize(),
                it.unit.strip().lower(),
                int(it.actual_cost_minor),
            )
            for it in payload.items
        )
        date_conflict = (
            payload.purchase_date is not None
            and existing.purchase_date != payload.purchase_date
        )
        receipt_conflict = existing.optional_receipt_id != payload.optional_receipt_id
        amount_conflict = existing.confirmed_total_minor != payload.confirmed_total_minor
        items_conflict = existing_sig != incoming_sig

        if amount_conflict or date_conflict or receipt_conflict or items_conflict:
            conflict_fields: list[str] = []
            if amount_conflict:
                conflict_fields.append("confirmed_total_minor")
            if date_conflict:
                conflict_fields.append("purchase_date")
            if receipt_conflict:
                conflict_fields.append("optional_receipt_id")
            if items_conflict:
                conflict_fields.append("items")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Idempotency key '{payload.idempotency_key}' was already used with "
                    f"conflicting material purchase data ({', '.join(conflict_fields)})."
                ),
            )
        return PurchaseOut(
            id=existing.id,
            budget_cycle_id=existing.budget_cycle_id,
            optional_receipt_id=existing.optional_receipt_id,
            purchase_date=existing.purchase_date,
            confirmed_total_minor=existing.confirmed_total_minor,
            confirmed_total_pkr=minor_to_pkr_str(existing.confirmed_total_minor),
            confirmation_status=existing.confirmation_status,
            idempotency_key=existing.idempotency_key,
            duplicate_prevented=True,
        )

    cycle = _get_active_budget(db, household.id)
    if not cycle:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active budget cycle found. Create a budget before confirming purchases.",
        )

    if payload.optional_receipt_id:
        rec = db.scalar(
            select(Receipt).where(
                Receipt.id == payload.optional_receipt_id,
                Receipt.household_id == household.id,
            )
        )
        if not rec:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced receipt not found in your household.",
            )

    purchase = Purchase(
        household_id=household.id,
        budget_cycle_id=cycle.id,
        optional_receipt_id=payload.optional_receipt_id,
        purchase_date=payload.purchase_date or karachi_today(),
        confirmed_total_minor=payload.confirmed_total_minor,
        confirmation_status="confirmed",
        idempotency_key=payload.idempotency_key,
    )
    db.add(purchase)
    try:
        db.flush()
    except Exception as exc:
        from sqlalchemy.exc import IntegrityError

        if isinstance(exc, IntegrityError):
            db.rollback()
            existing_after_race = db.scalar(
                select(Purchase).where(
                    Purchase.household_id == household.id,
                    Purchase.idempotency_key == payload.idempotency_key,
                )
            )
            if existing_after_race is not None:
                if existing_after_race.confirmed_total_minor != payload.confirmed_total_minor:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key already used with a different purchase amount.",
                    )
                return PurchaseOut(
                    id=existing_after_race.id,
                    budget_cycle_id=existing_after_race.budget_cycle_id,
                    optional_receipt_id=existing_after_race.optional_receipt_id,
                    purchase_date=existing_after_race.purchase_date,
                    confirmed_total_minor=existing_after_race.confirmed_total_minor,
                    confirmed_total_pkr=minor_to_pkr_str(existing_after_race.confirmed_total_minor),
                    confirmation_status=existing_after_race.confirmation_status,
                    idempotency_key=existing_after_race.idempotency_key,
                    duplicate_prevented=True,
                )
        raise

    for it in payload.items:
        db.add(
            PurchaseItem(
                purchase_id=purchase.id,
                canonical_product_id=it.canonical_product_id,
                quantity=it.quantity,
                unit=it.unit,
                actual_cost_minor=it.actual_cost_minor,
            )
        )

    record_household_event(
        db,
        household_id=household.id,
        event_type="PURCHASE_CONFIRMED",
        entity_type="purchase",
        entity_id=purchase.id,
        payload={
            "budget_cycle_id": cycle.id,
            "confirmed_total_minor": purchase.confirmed_total_minor,
        },
        idempotency_key=f"purchase_confirmed:{payload.idempotency_key}",
    )
    db.commit()
    process_pending_events_for_household(db, household_id=household.id)
    db.refresh(purchase)
    return PurchaseOut(
        id=purchase.id,
        budget_cycle_id=purchase.budget_cycle_id,
        optional_receipt_id=purchase.optional_receipt_id,
        purchase_date=purchase.purchase_date,
        confirmed_total_minor=purchase.confirmed_total_minor,
        confirmed_total_pkr=minor_to_pkr_str(purchase.confirmed_total_minor),
        confirmation_status=purchase.confirmation_status,
        idempotency_key=purchase.idempotency_key,
        duplicate_prevented=False,
    )


# --- Events ---


@router.get("/events", response_model=list[HouseholdEventOut])
def list_events(
    limit: int = Query(default=50, ge=1, le=200),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[HouseholdEventOut]:
    rows = db.scalars(
        select(HouseholdEvent)
        .where(HouseholdEvent.household_id == household.id)
        .order_by(HouseholdEvent.created_at.desc())
        .limit(limit)
    ).all()
    return [
        HouseholdEventOut(
            id=e.id,
            event_type=e.event_type,
            entity_type=e.entity_type,
            entity_id=e.entity_id,
            event_payload=json.loads(e.event_payload or "{}"),
            event_status=e.event_status,
            created_at=e.created_at,
        )
        for e in rows
    ]


# --- Household Private Data Deletion ---


@router.delete("/household/data", status_code=status.HTTP_200_OK)
def delete_household_data(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete all private household records while preserving public official prices."""
    for model in (
        HouseholdEvent,
        Purchase,
        ShoppingPlan,
        Receipt,
        Quotation,
        GroceryRequirement,
        PantryItem,
        ConsentRecord,
    ):
        rows = db.scalars(select(model).where(model.household_id == household.id)).all()
        for row in rows:
            db.delete(row)

    # Flush child tables before removing parent labels and budget cycles (FK RESTRICT safety)
    db.flush()

    for parent_model in (BudgetCycle, PrivateShopLabel):
        rows = db.scalars(
            select(parent_model).where(parent_model.household_id == household.id)
        ).all()
        for row in rows:
            db.delete(row)

    # Also remove any household-scoped private price observations (public ones have optional_household_id=NULL)
    priv_obs = db.scalars(
        select(PriceObservation).where(
            PriceObservation.optional_household_id == household.id
        )
    ).all()
    for obs in priv_obs:
        db.delete(obs)

    # Reset household profile to clean defaults
    household.household_label = "My Household"
    household.household_size = 4
    household.city_id = "lahore"
    household.preferred_language = "en"
    db.commit()
    return {"status": "deleted", "message": "All private household records deleted."}
