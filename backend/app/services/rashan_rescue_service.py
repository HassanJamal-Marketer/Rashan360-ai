"""Phase 7 Rashan Rescue service, immutable plan versioning, purchase accounting, and 10 ADK-ready tool contracts."""

from __future__ import annotations

import json
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.household import BudgetAdjustment, BudgetCycle, Household
from app.models.operations import GroceryRequirement, PantryItem
from app.models.planning import (
    HouseholdEvent,
    Purchase,
    ShoppingPlan,
    ShoppingPlanItem,
    ShoppingPlanVersion,
)
from app.optimization.models import CandidateOffer, ShoppingListOut, ShoppingListStoreGroup
from app.optimization.rescue.budget_calculator import calculate_budget_snapshot
from app.optimization.rescue.budget_optimizer import (
    compute_cash_flow,
    optimize_rescue_budget,
)
from app.optimization.rescue.models import (
    AlternativeScenario,
    BudgetInput,
    BudgetSnapshot,
    NetRequirementItem,
    PantryItemInput,
    RescueOptimizeRequest,
    RescuePlanResponse,
    RescueRequirementInput,
    ShortfallAnalysis,
)
from app.optimization.rescue.pantry_allocator import allocate_pantry_to_requirements
from app.optimization.rescue.scenario_generator import generate_scenarios
from app.optimization.rescue.shortfall_analyzer import analyze_shortfall
from app.services.events import record_household_event
from app.utils.finance import karachi_today, minor_to_pkr_str


# =====================================================================
# 10 REUSABLE ADK-READY AGENT TOOL CONTRACTS (PHASE 9 PREPARED)
# =====================================================================


def calculate_remaining_budget(
    budget: BudgetInput,
    *,
    reference_date: date | None = None,
) -> BudgetSnapshot:
    """ADK Tool Contract 1: Compute exact remaining budget, reserve, and available planning balance."""
    return calculate_budget_snapshot(budget, reference_date=reference_date)


def calculate_daily_allowance(
    budget: BudgetInput,
    *,
    reference_date: date | None = None,
) -> dict:
    """ADK Tool Contract 2: Compute Asia/Karachi salary-cycle daily allowance and daily spendable."""
    snap = calculate_budget_snapshot(budget, reference_date=reference_date)
    return {
        "days_remaining": snap.days_remaining,
        "daily_allowance_minor": snap.daily_allowance_minor,
        "daily_allowance_pkr": snap.daily_allowance_pkr,
        "daily_spendable_minor": snap.daily_spendable_minor,
        "daily_spendable_pkr": snap.daily_spendable_pkr,
        "warnings": snap.warnings,
    }


def calculate_net_requirements(
    requirements: list[RescueRequirementInput],
    pantry: list[PantryItemInput],
    *,
    reference_date: date | None = None,
) -> tuple[list[NetRequirementItem], list[str]]:
    """ADK Tool Contract 3: Priority-ordered, expiry-aware pantry deduction."""
    return allocate_pantry_to_requirements(requirements, pantry, reference_date=reference_date)


def analyze_budget_shortfall(
    budget_snapshot: BudgetSnapshot,
    essential_basket,
) -> ShortfallAnalysis:
    """ADK Tool Contract 4: Distinguish cash shortfall from missing offers or unknown costs."""
    return analyze_shortfall(budget_snapshot=budget_snapshot, essential_basket=essential_basket)


def generate_alternative_scenarios(
    request: RescueOptimizeRequest,
    *,
    budget_snapshot: BudgetSnapshot,
    net_requirements: list[NetRequirementItem],
    recommended_basket,
    essential_min_basket,
    full_target_cmp,
    shortfall: ShortfallAnalysis,
    deferred_products: list[str],
    db: Session | None = None,
    household_id: str | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    reference_date: date | None = None,
) -> list[AlternativeScenario]:
    """ADK Tool Contract 5: Generate distinct, calculated alternative shopping scenarios."""
    return generate_scenarios(
        request,
        budget_snapshot=budget_snapshot,
        net_requirements=net_requirements,
        recommended_basket=recommended_basket,
        essential_min_basket=essential_min_basket,
        full_target_cmp=full_target_cmp,
        shortfall=shortfall,
        deferred_products=deferred_products,
        db=db,
        household_id=household_id,
        candidate_offers=candidate_offers,
        reference_date=reference_date,
    )


def get_household_state(db: Session, household_id: str) -> dict:
    """ADK Tool Contract 6: Read authorized household budget, pantry, requirements, active plan, and review events."""
    hh = db.get(Household, household_id)
    if not hh:
        raise ValueError("Household not found.")

    cycle = db.scalar(
        select(BudgetCycle)
        .where(BudgetCycle.household_id == household_id, BudgetCycle.status == "active")
        .order_by(BudgetCycle.created_at.desc())
        .limit(1)
    )
    budget_snap: BudgetSnapshot | None = None
    if cycle:
        adj = int(
            db.scalar(
                select(func.coalesce(func.sum(BudgetAdjustment.adjustment_amount_minor), 0)).where(
                    BudgetAdjustment.budget_cycle_id == cycle.id,
                    BudgetAdjustment.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        purch = int(
            db.scalar(
                select(func.coalesce(func.sum(Purchase.confirmed_total_minor), 0)).where(
                    Purchase.budget_cycle_id == cycle.id,
                    Purchase.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        budget_snap = calculate_budget_snapshot(
            BudgetInput(
                allocated_budget_minor=cycle.allocated_budget_minor,
                opening_spending_minor=cycle.opening_spending_minor,
                confirmed_adjustments_minor=adj,
                confirmed_purchases_minor=purch,
                cycle_start_date=cycle.cycle_start_date,
                reset_date=cycle.reset_date,
            )
        )

    pantry_count = int(
        db.scalar(select(func.count(PantryItem.id)).where(PantryItem.household_id == household_id))
        or 0
    )
    req_count = int(
        db.scalar(
            select(func.count(GroceryRequirement.id)).where(
                GroceryRequirement.household_id == household_id
            )
        )
        or 0
    )
    active_plan = get_active_shopping_plan(db, household_id)
    pending_reviews = int(
        db.scalar(
            select(func.count(HouseholdEvent.id)).where(
                HouseholdEvent.household_id == household_id,
                HouseholdEvent.event_type == "PLAN_REVIEW_REQUESTED",
                HouseholdEvent.event_status == "pending",
            )
        )
        or 0
    )

    return {
        "household_id": hh.id,
        "city_id": hh.city_id,
        "household_size": hh.household_size,
        "budget": budget_snap.model_dump() if budget_snap else None,
        "pantry_count": pantry_count,
        "requirement_count": req_count,
        "active_plan": active_plan.model_dump() if active_plan else None,
        "pending_review_requests": pending_reviews,
    }


def _ensure_active_budget_cycle(
    db: Session,
    household_id: str,
    budget_in: BudgetInput,
) -> BudgetCycle:
    cycle = db.scalar(
        select(BudgetCycle)
        .where(BudgetCycle.household_id == household_id, BudgetCycle.status == "active")
        .order_by(BudgetCycle.created_at.desc())
        .limit(1)
    )
    if cycle:
        return cycle
    today = karachi_today()
    reset = budget_in.reset_date or date.fromordinal(
        today.toordinal() + (budget_in.custom_planning_days or 14)
    )
    cycle = BudgetCycle(
        household_id=household_id,
        cycle_start_date=budget_in.cycle_start_date or today,
        reset_date=reset,
        allocated_budget_minor=budget_in.allocated_budget_minor,
        opening_spending_minor=budget_in.opening_spending_minor,
        currency="PKR",
        status="active",
    )
    db.add(cycle)
    db.flush()
    return cycle


def optimize_grocery_basket(
    request: RescueOptimizeRequest,
    *,
    db: Session | None = None,
    household_id: str | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    reference_date: date | None = None,
    persist: bool = False,
) -> RescuePlanResponse:
    """ADK Tool Contract 7: Full Rashan Rescue budget optimization, shortfall, scenarios, and versioned proposal."""
    budget_snap = calculate_budget_snapshot(request.budget, reference_date=reference_date)
    net_reqs, pantry_warnings = allocate_pantry_to_requirements(
        request.requirements, request.pantry, reference_date=reference_date
    )

    opt = optimize_rescue_budget(
        request,
        budget_snapshot=budget_snap,
        net_requirements=net_reqs,
        db=db,
        household_id=household_id,
        candidate_offers=candidate_offers,
        reference_date=reference_date,
    )

    rec_basket = opt["recommended_basket"]
    ess_min_basket = opt["essential_min_basket"]
    shortfall = analyze_shortfall(budget_snapshot=budget_snap, essential_basket=ess_min_basket)
    proposed_cost = rec_basket.estimated_total_minor if rec_basket else 0
    cash_flow = compute_cash_flow(budget_snap, proposed_cost)

    scenarios = generate_scenarios(
        request,
        budget_snapshot=budget_snap,
        net_requirements=net_reqs,
        recommended_basket=rec_basket,
        essential_min_basket=ess_min_basket,
        full_target_cmp=opt["full_target_cmp"],
        shortfall=shortfall,
        deferred_products=opt["deferred_products"],
        db=db,
        household_id=household_id,
        candidate_offers=candidate_offers,
        reference_date=reference_date,
    )

    missing_products = list(rec_basket.missing_products) if rec_basket else []
    expl_parts: list[str] = []
    if opt["affordability_status"] == "AFFORDABLE":
        expl_parts.append(
            f"Proposed plan fits within your PKR {budget_snap.available_planning_pkr} available planning budget "
            f"(protecting PKR {budget_snap.protected_reserve_pkr} reserve)."
        )
    elif shortfall.has_shortfall:
        expl_parts.append(shortfall.explanation)
    elif rec_basket:
        expl_parts.append(rec_basket.explanation)
    if opt["deferred_products"]:
        expl_parts.append(f"Deferred non-essential items to protect essentials: {', '.join(opt['deferred_products'])}.")

    plan_id = str(uuid.uuid4())
    version_id = str(uuid.uuid4())
    version_num = 1
    now = utcnow()

    response = RescuePlanResponse(
        plan_id=plan_id,
        plan_version_id=version_id,
        version_number=version_num,
        plan_status="proposed",
        approval_status="proposed",
        needs_review=False,
        created_at=now,
        city_id=request.city_id,
        budget_snapshot=budget_snap,
        net_requirements=net_reqs,
        pantry_warnings=pantry_warnings,
        affordability_status=opt["affordability_status"],
        completeness_status=opt["completeness_status"],
        solver_status=opt["solver_status"],
        essential_coverage_pct=opt["essential_coverage_pct"],
        target_coverage_pct=opt["target_coverage_pct"],
        selected_strategy=opt["selected_strategy"],
        recommended_basket=rec_basket,
        deferred_requirements=opt["deferred_products"],
        missing_products=missing_products,
        cash_flow=cash_flow,
        shortfall=shortfall,
        scenarios=scenarios,
        pbs_reference_basket=opt["pbs_reference_basket"],
        price_observation_ids=opt["price_observation_ids"],
        explanation=" ".join(expl_parts).strip() or "Rashan Rescue plan generated.",
    )

    if persist and db is not None and household_id is not None:
        cycle = _ensure_active_budget_cycle(db, household_id, request.budget)
        # Always create a new ShoppingPlan + immutable ShoppingPlanVersion (never overwrites an approved plan!)
        sp = ShoppingPlan(
            id=plan_id,
            household_id=household_id,
            budget_cycle_id=cycle.id,
            plan_status="proposed",
            active_version_id=version_id,
            created_at=now,
            updated_at=now,
        )
        db.add(sp)
        db.flush()

        spv = ShoppingPlanVersion(
            id=version_id,
            shopping_plan_id=sp.id,
            version_number=1,
            estimated_total_minor=proposed_cost or 0,
            estimated_additional_cost_minor=(rec_basket.additional_costs_minor or 0) if rec_basket else 0,
            available_budget_minor=budget_snap.available_planning_minor,
            protected_reserve_minor=budget_snap.protected_reserve_minor,
            shortfall_minor=shortfall.estimated_shortfall_minor,
            affordability_status=opt["affordability_status"],
            completeness_status=opt["completeness_status"],
            solver_status=opt["solver_status"],
            selected_strategy=opt["selected_strategy"],
            needs_review=False,
            input_snapshot=request.model_dump_json(),
            source_snapshot=json.dumps(opt["price_observation_ids"]),
            result_snapshot_json=response.model_dump_json(),
            generation_reason="rashan_rescue_optimize",
            approval_status="proposed",
            created_at=now,
        )
        db.add(spv)
        db.flush()

        # Persist line items for traceability
        if rec_basket:
            for st in rec_basket.stores:
                for alloc in st.allocations:
                    db.add(
                        ShoppingPlanItem(
                            plan_version_id=spv.id,
                            canonical_product_id=alloc.canonical_product_id,
                            required_quantity=alloc.purchased_quantity,
                            purchase_quantity=alloc.purchased_quantity,
                            package_count=alloc.package_count,
                            unit=alloc.normalized_unit,
                            estimated_cost_minor=alloc.total_cost_minor,
                            substitution_status="none",
                        )
                    )
        db.commit()

    return response


def get_active_shopping_plan(db: Session, household_id: str) -> RescuePlanResponse | None:
    """ADK Tool Contract 8: Return the household's latest approved active shopping plan."""
    sp = db.scalar(
        select(ShoppingPlan)
        .where(ShoppingPlan.household_id == household_id, ShoppingPlan.plan_status == "approved")
        .order_by(ShoppingPlan.updated_at.desc())
        .limit(1)
    )
    if not sp or not sp.active_version_id:
        return None
    spv = db.get(ShoppingPlanVersion, sp.active_version_id)
    if not spv or not spv.result_snapshot_json or spv.result_snapshot_json == "{}":
        return None
    res = RescuePlanResponse.model_validate_json(spv.result_snapshot_json)
    res.plan_status = sp.plan_status
    res.approval_status = spv.approval_status
    res.needs_review = spv.needs_review
    return res


def save_confirmed_plan(
    db: Session,
    *,
    household_id: str,
    plan_id: str,
    expected_version_id: str | None = None,
) -> RescuePlanResponse:
    """ADK Tool Contract 9: Explicit human approval (transactional, idempotent, never deducts budget)."""
    sp = db.scalar(
        select(ShoppingPlan).where(
            ShoppingPlan.id == plan_id,
            ShoppingPlan.household_id == household_id,
        )
    )
    if not sp or not sp.active_version_id:
        raise ValueError("Shopping plan not found.")
    if expected_version_id and sp.active_version_id != expected_version_id:
        raise RuntimeError("Plan version mismatch; reload and review the latest proposal before approving.")

    spv = db.get(ShoppingPlanVersion, sp.active_version_id)
    if not spv:
        raise ValueError("Plan version not found.")
    if sp.plan_status == "cancelled":
        raise RuntimeError("Cannot approve a cancelled shopping plan.")

    # Idempotent approval: if already approved, return immutable snapshot cleanly
    if sp.plan_status == "approved" and spv.approval_status == "approved":
        res = RescuePlanResponse.model_validate_json(spv.result_snapshot_json)
        res.plan_status = "approved"
        res.approval_status = "approved"
        return res

    # Supersede any previously approved plan without mutating its immutable version snapshot
    prev_approved = list(
        db.scalars(
            select(ShoppingPlan).where(
                ShoppingPlan.household_id == household_id,
                ShoppingPlan.plan_status == "approved",
                ShoppingPlan.id != sp.id,
            )
        )
    )
    for old_sp in prev_approved:
        old_sp.plan_status = "superseded"

    now = utcnow()
    sp.plan_status = "approved"
    sp.updated_at = now
    spv.approval_status = "approved"
    spv.approved_at = now

    record_household_event(
        db,
        household_id=household_id,
        event_type="PLAN_APPROVED",
        entity_type="shopping_plan_version",
        entity_id=spv.id,
        payload={
            "plan_id": sp.id,
            "estimated_total_minor": spv.estimated_total_minor,
            "protected_reserve_minor": spv.protected_reserve_minor,
        },
        idempotency_key=f"plan_approved:{household_id}:{spv.id}",
    )
    db.commit()

    res = RescuePlanResponse.model_validate_json(spv.result_snapshot_json)
    res.plan_status = "approved"
    res.approval_status = "approved"
    return res


def record_confirmed_purchase(
    db: Session,
    *,
    household_id: str,
    confirmed_total_minor: int,
    idempotency_key: str,
    purchase_date: date | None = None,
    optional_receipt_id: str | None = None,
) -> dict:
    """ADK Tool Contract 10: Record actual confirmed purchase (idempotent, rejects conflicting reuse, never mutates approved plan estimate)."""
    if confirmed_total_minor < 0:
        raise ValueError("confirmed_total_minor must be non-negative.")

    existing = db.scalar(
        select(Purchase).where(
            Purchase.household_id == household_id,
            Purchase.idempotency_key == idempotency_key,
        )
    )
    if existing:
        if existing.confirmed_total_minor != confirmed_total_minor:
            raise RuntimeError(
                f"Idempotency key '{idempotency_key}' was already used with a different purchase amount."
            )
        return {
            "purchase_id": existing.id,
            "confirmed_total_minor": existing.confirmed_total_minor,
            "confirmed_total_pkr": minor_to_pkr_str(existing.confirmed_total_minor),
            "idempotent_replay": True,
        }

    cycle = db.scalar(
        select(BudgetCycle)
        .where(BudgetCycle.household_id == household_id, BudgetCycle.status == "active")
        .order_by(BudgetCycle.created_at.desc())
        .limit(1)
    )
    if not cycle:
        raise ValueError("No active budget cycle found for household.")

    purch = Purchase(
        household_id=household_id,
        budget_cycle_id=cycle.id,
        optional_receipt_id=optional_receipt_id,
        purchase_date=purchase_date or karachi_today(),
        confirmed_total_minor=confirmed_total_minor,
        confirmation_status="confirmed",
        idempotency_key=idempotency_key,
    )
    db.add(purch)
    db.flush()

    record_household_event(
        db,
        household_id=household_id,
        event_type="PURCHASE_CONFIRMED",
        entity_type="purchase",
        entity_id=purch.id,
        payload={"confirmed_total_minor": confirmed_total_minor},
        idempotency_key=f"purchase_confirmed:{household_id}:{idempotency_key}",
    )
    db.commit()
    return {
        "purchase_id": purch.id,
        "confirmed_total_minor": purch.confirmed_total_minor,
        "confirmed_total_pkr": minor_to_pkr_str(purch.confirmed_total_minor),
        "idempotent_replay": False,
    }


def generate_plan_shopping_list(plan: RescuePlanResponse) -> ShoppingListOut:
    """Build store-grouped shopping list directly from a Rashan Rescue plan."""
    basket = plan.recommended_basket
    groups: list[ShoppingListStoreGroup] = []
    lines: list[str] = [
        f"Rashan360 AI — Rashan Rescue Shopping List (Plan {plan.plan_id[:8]})",
        f"City: {plan.city_id} | Status: {plan.approval_status} | Essential Coverage: {plan.essential_coverage_pct}%",
        "",
    ]
    if basket:
        for st in basket.stores:
            groups.append(
                ShoppingListStoreGroup(
                    store_key=st.store_key,
                    store_name=st.store_name,
                    retailer_name=st.retailer_name,
                    location_note=", ".join(sorted({a.location_scope for a in st.allocations})),
                    items=list(st.allocations),
                    product_subtotal_minor=st.product_subtotal_minor,
                    additional_costs_minor=st.additional_costs_minor,
                    estimated_store_total_minor=st.estimated_store_total_minor,
                    unknown_cost_fields=list(st.unknown_cost_fields),
                )
            )
            lines.append(f"=== {st.store_name} ===")
            for it in st.allocations:
                lines.append(
                    f"  - {it.package_count} x {it.original_product_name} ({it.package_quantity} {it.package_unit}) "
                    f"= PKR {minor_to_pkr_str(it.total_cost_minor)}"
                )
            lines.append("")

    if plan.deferred_requirements:
        lines.append(f"Deferred non-essential items: {', '.join(plan.deferred_requirements)}")
    if plan.missing_products:
        lines.append("Missing items: " + ", ".join(m.product_id for m in plan.missing_products))

    return ShoppingListOut(
        comparison_id=plan.plan_id,
        strategy=plan.selected_strategy or "balanced",
        city_id=plan.city_id,
        generated_at=utcnow(),
        store_groups=groups,
        product_subtotal_minor=basket.product_subtotal_minor if basket else 0,
        additional_costs_minor=basket.additional_costs_minor if basket else 0,
        estimated_total_minor=basket.estimated_total_minor if basket else 0,
        missing_products=plan.missing_products,
        warnings=basket.warnings if basket else [],
        copyable_text="\n".join(lines),
    )
