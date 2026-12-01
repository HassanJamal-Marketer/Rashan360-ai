"""Deterministic Approved-Plan Evaluator, Impact Analyzer, and Adaptive Replanning Engine.

Works 100% deterministically without Gemini (template-based grounded explanations).
Reuses Rashan Rescue (`optimize_grocery_basket`) and MartCompare (`load_candidate_offers_from_db`)
without duplicating budget or optimization logic.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.adaptive import AdaptivePlanRevision
from app.models.base import utcnow
from app.models.household import BudgetAdjustment, BudgetCycle, Household, HouseholdPreference
from app.models.operations import GroceryRequirement, PantryItem
from app.models.planning import (
    Purchase,
    PurchaseItem,
    ShoppingPlan,
    ShoppingPlanItem,
    ShoppingPlanVersion,
)
from app.optimization.models import CandidateOffer
from app.optimization.rescue.budget_calculator import calculate_budget_snapshot
from app.optimization.rescue.models import (
    BudgetInput,
    PantryItemInput,
    RescueOptimizeRequest,
    RescueRequirementInput,
    ReserveConfig,
)
from app.services.adaptive.notification_service import create_notification_idempotent
from app.services.adaptive.plan_diff_service import build_financial_comparison, build_plan_diff
from app.services.events import record_household_event
from app.services.rashan_rescue_service import optimize_grocery_basket
from app.tools.context import ToolExecutionContext
from app.utils.finance import karachi_today, minor_to_pkr_str


def serialize_revision(rev: AdaptivePlanRevision) -> dict[str, Any]:
    return {
        "id": rev.id,
        "original_plan_id": rev.original_plan_id,
        "original_plan_version_id": rev.original_plan_version_id,
        "proposed_plan_version_id": rev.proposed_plan_version_id,
        "triggering_event_ids": json.loads(rev.triggering_event_ids_json or "[]"),
        "household_state_hash": rev.household_state_hash,
        "plan_evaluation_status": rev.plan_evaluation_status,
        "revision_status": rev.revision_status,
        "impact_analysis": json.loads(rev.impact_analysis_json or "{}"),
        "plan_diff": json.loads(rev.plan_diff_json or "[]"),
        "financial_comparison": json.loads(rev.financial_comparison_json or "{}"),
        "revised_plan": json.loads(rev.revised_plan_json or "{}"),
        "explanation_text": rev.explanation_text,
        "explanation_source": rev.explanation_source,
        "pending_action_id": rev.pending_action_id,
        "created_at": rev.created_at.isoformat(),
        "updated_at": rev.updated_at.isoformat(),
        "resolved_at": rev.resolved_at.isoformat() if rev.resolved_at else None,
    }


def _get_active_approved_plan(
    db: Session, household_id: str
) -> tuple[ShoppingPlan | None, ShoppingPlanVersion | None]:
    plan = db.scalar(
        select(ShoppingPlan)
        .where(
            ShoppingPlan.household_id == household_id,
            ShoppingPlan.plan_status == "approved",
        )
        .order_by(ShoppingPlan.updated_at.desc())
        .limit(1)
    )
    if plan is None:
        return None, None
    ver: ShoppingPlanVersion | None = None
    if plan.active_version_id:
        ver = db.get(ShoppingPlanVersion, plan.active_version_id)
    if ver is None:
        ver = db.scalar(
            select(ShoppingPlanVersion)
            .where(ShoppingPlanVersion.shopping_plan_id == plan.id)
            .order_by(ShoppingPlanVersion.version_number.desc())
            .limit(1)
        )
    return plan, ver


def _load_original_plan_items(
    db: Session, version: ShoppingPlanVersion
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(ShoppingPlanItem).where(ShoppingPlanItem.plan_version_id == version.id)
    ).all()
    if rows:
        return [
            {
                "canonical_product_id": r.canonical_product_id,
                "optional_store_id": r.optional_store_id,
                "required_quantity": str(Decimal(r.required_quantity).normalize()),
                "purchase_quantity": str(Decimal(r.purchase_quantity).normalize()),
                "unit": r.unit,
                "estimated_cost_minor": r.estimated_cost_minor,
            }
            for r in rows
        ]
    # Fallback to immutable result_snapshot_json allocations if ShoppingPlanItem rows weren't materialized
    try:
        snap = json.loads(version.result_snapshot_json or "{}")
    except json.JSONDecodeError:
        snap = {}
    allocs = (
        snap.get("recommended_basket", {}).get("allocations", [])
        if isinstance(snap.get("recommended_basket"), dict)
        else []
    )
    out: list[dict[str, Any]] = []
    for a in allocs:
        out.append(
            {
                "canonical_product_id": a.get("canonical_product_id"),
                "optional_store_id": a.get("store_key"),
                "store_name": a.get("store_name"),
                "brand_name": a.get("brand_name"),
                "required_quantity": str(a.get("purchased_quantity", "1")),
                "purchase_quantity": str(a.get("purchased_quantity", "1")),
                "unit": a.get("package_unit", "unit"),
                "estimated_cost_minor": int(a.get("total_cost_minor", 0)),
            }
        )
    return out


def _get_purchased_quantities_for_cycle(
    db: Session, household_id: str, budget_cycle_id: str
) -> dict[str, Decimal]:
    """Single consistent remaining-requirement accounting: sum confirmed PurchaseItems in active cycle."""
    rows = db.execute(
        select(PurchaseItem.canonical_product_id, PurchaseItem.quantity)
        .join(Purchase, PurchaseItem.purchase_id == Purchase.id)
        .where(
            Purchase.household_id == household_id,
            Purchase.budget_cycle_id == budget_cycle_id,
            Purchase.confirmation_status == "confirmed",
            PurchaseItem.canonical_product_id.is_not(None),
        )
    ).all()
    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for pid, qty in rows:
        if pid:
            totals[pid] += Decimal(str(qty))
    return dict(totals)


def _compute_updated_original_cost_minor(
    *,
    original_items: list[dict[str, Any]],
    remaining_reqs: list[RescueRequirementInput],
    original_additional_cost_minor: int,
    candidate_offers: list[CandidateOffer] | None,
) -> tuple[int | None, list[dict[str, Any]]]:
    """Estimate updated cost of remaining original items (preserving original store/brand where possible)."""
    if not remaining_reqs:
        return 0, []
    orig_by_prod = {it["canonical_product_id"]: it for it in original_items}
    subtotal = 0
    price_impacts: list[dict[str, Any]] = []

    for req in remaining_reqs:
        orig = orig_by_prod.get(req.product_id)
        if orig is None:
            return None, price_impacts

        orig_cost = int(orig.get("estimated_cost_minor", 0))
        orig_store = orig.get("optional_store_id") or orig.get("store_name")
        updated_cost = orig_cost

        if candidate_offers:
            # Prefer updated offer from the same store/brand as the original plan
            matching = [
                o
                for o in candidate_offers
                if o.canonical_product_id == req.product_id
                and (not orig_store or o.store_key == orig_store or o.store_name == orig_store)
            ]
            if matching:
                # Pick latest observation for the same original store
                matching.sort(key=lambda o: (o.observation_date, o.amount_minor), reverse=True)
                chosen = matching[0]
                if chosen.package_quantity > 0:
                    pkgs = int((req.target_quantity / chosen.package_quantity).to_integral_value())
                    if pkgs * chosen.package_quantity < req.target_quantity:
                        pkgs += 1
                    updated_cost = pkgs * chosen.amount_minor

        subtotal += updated_cost
        if updated_cost != orig_cost:
            price_impacts.append(
                {
                    "canonical_product_id": req.product_id,
                    "previous_cost_minor": orig_cost,
                    "updated_cost_minor": updated_cost,
                    "difference_minor": updated_cost - orig_cost,
                }
            )

    return subtotal + original_additional_cost_minor, price_impacts


def evaluate_and_replan_household(
    db: Session,
    *,
    household_id: str,
    triggering_event_ids: list[str] | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    reference_date: date | None = None,
    default_travel_cost_minor: int | None = None,
    force_recalculate: bool = False,
) -> dict[str, Any]:
    """Deterministically evaluate the active approved plan and propose a revision if warranted.

    NEVER replaces the original approved plan, NEVER deducts budget, NEVER releases reserve.
    """
    today = reference_date or karachi_today()
    hh = db.get(Household, household_id)
    if hh is None:
        return {"plan_evaluation_status": "NO_ACTIVE_PLAN", "revision": None}

    plan, orig_ver = _get_active_approved_plan(db, household_id)
    if plan is None or orig_ver is None:
        return {"plan_evaluation_status": "NO_ACTIVE_PLAN", "revision": None}

    cycle = db.scalar(
        select(BudgetCycle)
        .where(BudgetCycle.household_id == household_id, BudgetCycle.status == "active")
        .order_by(BudgetCycle.created_at.desc())
    )
    if cycle is None:
        return {"plan_evaluation_status": "NO_ACTIVE_PLAN", "revision": None}

    if cycle.reset_date < today:
        return {"plan_evaluation_status": "PLAN_EXPIRED", "revision": None}

    pref = db.get(HouseholdPreference, household_id)
    adj_sum = int(
        db.scalar(
            select(func.coalesce(func.sum(BudgetAdjustment.adjustment_amount_minor), 0)).where(
                BudgetAdjustment.budget_cycle_id == cycle.id,
                BudgetAdjustment.confirmation_status == "confirmed",
            )
        )
        or 0
    )
    purch_sum = int(
        db.scalar(
            select(func.coalesce(func.sum(Purchase.confirmed_total_minor), 0)).where(
                Purchase.budget_cycle_id == cycle.id,
                Purchase.confirmation_status == "confirmed",
            )
        )
        or 0
    )
    reserve_minor = orig_ver.protected_reserve_minor
    reserve_cfg = (
        ReserveConfig(mode="fixed_pkr", fixed_minor=reserve_minor)
        if reserve_minor > 0
        else ReserveConfig(mode="none")
    )
    budget_in = BudgetInput(
        allocated_budget_minor=cycle.allocated_budget_minor,
        opening_spending_minor=cycle.opening_spending_minor,
        confirmed_adjustments_minor=adj_sum,
        confirmed_purchases_minor=purch_sum,
        reserve=reserve_cfg,
        cycle_start_date=cycle.cycle_start_date,
        reset_date=cycle.reset_date,
    )
    budget_snap = calculate_budget_snapshot(budget_in, reference_date=today)

    # Single consistent remaining-requirement accounting: subtract confirmed cycle purchases
    purchased_qty_map = _get_purchased_quantities_for_cycle(db, household_id, cycle.id)
    reqs = db.scalars(
        select(GroceryRequirement).where(GroceryRequirement.household_id == household_id)
    ).all()
    pantry = db.scalars(
        select(PantryItem).where(PantryItem.household_id == household_id)
    ).all()

    remaining_reqs: list[RescueRequirementInput] = []
    for r in reqs:
        pid = r.canonical_product_id or r.original_product_name.lower()
        bought = purchased_qty_map.get(pid, Decimal("0"))
        net_qty = Decimal(r.required_quantity) - bought
        if net_qty > 0:
            raw_prio = (r.priority or "optional").upper()
            prio = raw_prio if raw_prio in ("ESSENTIAL", "IMPORTANT", "OPTIONAL") else "OPTIONAL"
            remaining_reqs.append(
                RescueRequirementInput(
                    product_id=pid,
                    target_quantity=net_qty,
                    unit=r.unit,
                    priority=prio,  # type: ignore[arg-type]
                    allow_substitution=r.substitution_allowed,
                )
            )

    pantry_inputs = [
        PantryItemInput(
            product_id=p.canonical_product_id or p.original_product_name.lower(),
            available_quantity=Decimal(p.available_quantity),
            unit=p.unit,
            expiry_date=p.optional_expiry_date,
        )
        for p in pantry
    ]

    orig_items = _load_original_plan_items(db, orig_ver)
    orig_remaining_minor = sum(
        int(it.get("estimated_cost_minor", 0))
        for it in orig_items
        if purchased_qty_map.get(it["canonical_product_id"], Decimal("0"))
        < Decimal(str(it.get("required_quantity", "1")))
    ) + int(orig_ver.estimated_additional_cost_minor)

    updated_orig_minor, price_impacts = _compute_updated_original_cost_minor(
        original_items=orig_items,
        remaining_reqs=remaining_reqs,
        original_additional_cost_minor=int(orig_ver.estimated_additional_cost_minor),
        candidate_offers=candidate_offers,
    )

    travel_fee = (
        default_travel_cost_minor
        if default_travel_cost_minor is not None
        else (
            orig_ver.estimated_additional_cost_minor
            if orig_ver.estimated_additional_cost_minor > 0
            else (pref.estimated_travel_cost_minor if pref else 0)
        )
    )

    # Re-run deterministic Rashan Rescue optimizer on remaining requirements ONLY
    revised_plan_dict: dict[str, Any] = {}
    revised_remaining_minor: int | None = None
    revised_allocations: list[dict[str, Any]] = []
    deferred_prods: list[str] = []
    missing_prods: list[str] = []
    proposed_version_id: str | None = None

    if remaining_reqs:
        opt_req = RescueOptimizeRequest(
            city_id=hh.city_id or "lahore",
            household_size=hh.household_size,
            budget=budget_in,
            pantry=pantry_inputs,
            requirements=remaining_reqs,
            maximum_stores=pref.maximum_stores if pref else 2,
            shopping_method="IN_STORE",
            default_travel_cost_minor=travel_fee,
            allow_unknown_stock=True,
            allow_conditional_offers=False,
        )
        opt_res = optimize_grocery_basket(
            opt_req,
            db=db,
            household_id=household_id,
            candidate_offers=candidate_offers,
            reference_date=today,
            persist=False,
        )
        revised_plan_dict = opt_res.model_dump(mode="json")
        rec_basket = revised_plan_dict.get("recommended_basket")
        if isinstance(rec_basket, dict):
            revised_remaining_minor = rec_basket.get("estimated_total_minor")
            revised_allocations = list(rec_basket.get("allocations") or [])
            if not revised_allocations and isinstance(rec_basket.get("stores"), list):
                for st in rec_basket["stores"]:
                    if isinstance(st, dict) and isinstance(st.get("allocations"), list):
                        revised_allocations.extend(st["allocations"])
        deferred_prods = list(revised_plan_dict.get("deferred_requirements") or [])
        missing_prods = [m.get("product_id", "") for m in (revised_plan_dict.get("missing_products") or [])]
    else:
        revised_remaining_minor = 0

    # Classify plan evaluation status
    if missing_prods:
        eval_status = "INSUFFICIENT_PRICE_DATA"
    elif (
        (updated_orig_minor is not None and updated_orig_minor > budget_snap.available_planning_minor)
        or (
            revised_remaining_minor is not None
            and revised_remaining_minor > budget_snap.available_planning_minor
        )
    ):
        eval_status = "BUDGET_SHORTFALL"
    elif price_impacts or (
        updated_orig_minor is not None
        and revised_remaining_minor is not None
        and revised_remaining_minor < updated_orig_minor
    ):
        eval_status = "REVIEW_RECOMMENDED"
    elif purchased_qty_map:
        eval_status = "REQUIREMENTS_CHANGED"
    else:
        eval_status = "STILL_FEASIBLE"

    fin_comp = build_financial_comparison(
        original_approved_total_minor=orig_ver.estimated_total_minor + orig_ver.estimated_additional_cost_minor,
        original_remaining_cost_minor=orig_remaining_minor,
        updated_original_remaining_cost_minor=updated_orig_minor,
        revised_remaining_cost_minor=revised_remaining_minor,
        actual_remaining_budget_minor=budget_snap.remaining_budget_minor,
        protected_reserve_minor=reserve_minor,
        same_basket_completeness=(len(missing_prods) == 0 and len(deferred_prods) == 0),
    )

    plan_diff = build_plan_diff(
        original_items=orig_items,
        purchased_quantities=purchased_qty_map,
        revised_items=revised_allocations,
        deferred_products=deferred_prods,
        missing_products=missing_prods,
    )

    impact_analysis = {
        "triggering_event_ids": triggering_event_ids or [],
        "original_plan_id": plan.id,
        "original_plan_version_id": orig_ver.id,
        "plan_evaluation_status": eval_status,
        "price_impacts": price_impacts,
        "purchased_quantities": {k: str(v.normalize()) for k, v in purchased_qty_map.items()},
        "remaining_requirement_count": len(remaining_reqs),
        "available_planning_pkr": budget_snap.available_planning_pkr,
        "protected_reserve_pkr": budget_snap.protected_reserve_pkr,
        "remaining_shortfall_pkr": fin_comp["remaining_shortfall_pkr"],
    }

    # Build deterministic grounded explanation (no Gemini required!)
    explanation = _build_deterministic_explanation(eval_status, fin_comp, price_impacts)

    # Compute state hash & dedup fingerprint
    ctx = ToolExecutionContext(db=db, household_id=household_id, conversation_id="adaptive")
    state_hash = ctx.compute_household_state_hash()
    fp_raw = json.dumps(
        {
            "orig_ver": orig_ver.id,
            "state_hash": state_hash,
            "eval_status": eval_status,
            "updated_orig": updated_orig_minor,
            "revised": revised_remaining_minor,
        },
        sort_keys=True,
    )
    dedup_fp = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:40]

    # Do not create duplicate proposal or regenerate a rejected proposal on unchanged state!
    existing_rev = db.scalar(
        select(AdaptivePlanRevision).where(
            AdaptivePlanRevision.household_id == household_id,
            AdaptivePlanRevision.dedup_fingerprint == dedup_fp,
        )
    )
    if existing_rev is not None and not force_recalculate:
        return {
            "plan_evaluation_status": eval_status,
            "revision": serialize_revision(existing_rev),
            "deduplicated": True,
        }

    # If plan is STILL_FEASIBLE and no material change, record evaluation without creating noise
    if eval_status == "STILL_FEASIBLE" and not force_recalculate:
        return {
            "plan_evaluation_status": "STILL_FEASIBLE",
            "revision": None,
            "impact_analysis": impact_analysis,
            "financial_comparison": fin_comp,
            "explanation_text": explanation,
            "deduplicated": False,
        }

    # Supersede any prior open PROPOSED/AWAITING_APPROVAL revisions for this plan
    prior_open = db.scalars(
        select(AdaptivePlanRevision).where(
            AdaptivePlanRevision.household_id == household_id,
            AdaptivePlanRevision.original_plan_id == plan.id,
            AdaptivePlanRevision.revision_status.in_(("PROPOSED", "AWAITING_APPROVAL")),
        )
    ).all()
    now = utcnow()
    for old_rev in prior_open:
        old_rev.revision_status = "SUPERSEDED"
        old_rev.resolved_at = now

    # Create a new unapproved ShoppingPlanVersion snapshot (NEVER activates or modifies approved plan!)
    max_vnum = (
        db.scalar(
            select(func.max(ShoppingPlanVersion.version_number)).where(
                ShoppingPlanVersion.shopping_plan_id == plan.id
            )
        )
        or 1
    )
    new_ver = ShoppingPlanVersion(
        shopping_plan_id=plan.id,
        version_number=int(max_vnum) + 1,
        previous_version_id=orig_ver.id,
        estimated_total_minor=revised_remaining_minor or 0,
        estimated_additional_cost_minor=travel_fee,
        available_budget_minor=budget_snap.available_planning_minor,
        protected_reserve_minor=reserve_minor,
        shortfall_minor=fin_comp["remaining_shortfall_minor"],
        affordability_status=(
            "SHORTFALL" if fin_comp["remaining_shortfall_minor"] > 0 else "AFFORDABLE"
        ),
        completeness_status="COMPLETE" if not missing_prods else "INCOMPLETE",
        solver_status="OPTIMAL" if revised_remaining_minor is not None else "INFEASIBLE",
        needs_review=True,
        result_snapshot_json=json.dumps(revised_plan_dict),
        generation_reason=f"adaptive_{eval_status.lower()}",
        approval_status="proposed",
    )
    db.add(new_ver)
    db.flush()
    proposed_version_id = new_ver.id

    revision = AdaptivePlanRevision(
        household_id=household_id,
        original_plan_id=plan.id,
        original_plan_version_id=orig_ver.id,
        proposed_plan_version_id=proposed_version_id,
        triggering_event_ids_json=json.dumps(triggering_event_ids or []),
        household_state_hash=state_hash,
        dedup_fingerprint=dedup_fp,
        plan_evaluation_status=eval_status,
        revision_status="PROPOSED",
        impact_analysis_json=json.dumps(impact_analysis),
        plan_diff_json=json.dumps(plan_diff),
        financial_comparison_json=json.dumps(fin_comp),
        revised_plan_json=json.dumps(revised_plan_dict),
        explanation_text=explanation,
        explanation_source="deterministic_template",
    )
    db.add(revision)
    db.flush()

    record_household_event(
        db,
        household_id=household_id,
        event_type="PLAN_REVISION_PROPOSED",
        entity_type="adaptive_plan_revision",
        entity_id=revision.id,
        payload={
            "original_plan_id": plan.id,
            "evaluation_status": eval_status,
            "remaining_shortfall_minor": fin_comp["remaining_shortfall_minor"],
        },
        idempotency_key=f"plan_rev_proposed:{dedup_fp}",
    )

    severity = "action_required" if eval_status in {"BUDGET_SHORTFALL", "OFFER_UNAVAILABLE"} else "warning"
    title = (
        "Grocery plan shortfall — review required"
        if eval_status == "BUDGET_SHORTFALL"
        else "Revised shopping plan proposal available"
    )
    create_notification_idempotent(
        db,
        household_id=household_id,
        notification_type=f"ADAPTIVE_{eval_status}",
        severity=severity,
        title=title,
        message=explanation,
        dedup_key=f"rev:{dedup_fp}",
        event_id=(triggering_event_ids[0] if triggering_event_ids else None),
        revision_id=revision.id,
    )

    db.commit()
    db.refresh(revision)
    return {
        "plan_evaluation_status": eval_status,
        "revision": serialize_revision(revision),
        "deduplicated": False,
    }


def _build_deterministic_explanation(
    eval_status: str,
    fin: dict[str, Any],
    price_impacts: list[dict[str, Any]],
) -> str:
    if eval_status == "BUDGET_SHORTFALL":
        base = (
            f"Your remaining grocery budget is PKR {fin['actual_remaining_budget_pkr']} "
            f"(PKR {fin['available_planning_pkr']} available after protecting your PKR {fin['protected_reserve_pkr']} reserve). "
            f"The revised essential basket costs PKR {fin['revised_remaining_cost_pkr']}, leaving a remaining shortfall of "
            f"PKR {fin['remaining_shortfall_pkr']}."
        )
        if fin.get("estimated_savings_minor"):
            base += f" Switching to an eligible alternative reduces the updated basket cost by PKR {fin['estimated_savings_pkr']}."
        return base
    if eval_status == "REVIEW_RECOMMENDED":
        if fin.get("estimated_savings_minor"):
            return (
                f"Offer prices changed on {len(price_impacts)} item(s). An eligible alternative reduces your remaining "
                f"basket cost from PKR {fin['updated_original_remaining_cost_pkr']} to PKR {fin['revised_remaining_cost_pkr']} "
                f"(estimated savings: PKR {fin['estimated_savings_pkr']}; projected remaining budget: PKR {fin['projected_remaining_budget_pkr']})."
            )
        return (
            f"Updated eligible prices changed your remaining basket estimate to PKR {fin['revised_remaining_cost_pkr']} "
            f"(projected unallocated after reserve: PKR {fin['projected_unallocated_pkr']}). Review before approving."
        )
    if eval_status == "REQUIREMENTS_CHANGED":
        return (
            f"Remaining grocery needs were updated after confirmed purchases/pantry changes. "
            f"Remaining basket estimate is PKR {fin['revised_remaining_cost_pkr']} against PKR {fin['available_planning_pkr']} available."
        )
    return (
        f"Your approved shopping plan remains feasible (estimated remaining cost PKR {fin['revised_remaining_cost_pkr'] or '0.00'} "
        f"within PKR {fin['available_planning_pkr']} available planning funds)."
    )
