"""Deterministic Confirmed Spending Analytics, Category Reconciliation, Budget Utilization,
Spending Pace, Future Projections, Savings Intelligence, Receipt Summary & Insights (Sections 18–26).

Rules:
- Counts ONLY confirmed Purchase transactions (`confirmation_status == 'confirmed'`).
- NEVER counts unconfirmed receipts, private quotations, proposed plans, or approved unpurchased plans.
- Keeps opening_spending_minor strictly separate as `unallocated_historical_spending` (never fabricates categories).
- Reuses `calculate_budget_snapshot` from Rashan Rescue without duplicating budget arithmetic.
- Preserves negative remaining balances and never clamps utilization at 100%.
- Never adds overlapping receipt findings into a misleading total or claims PBS differences as overcharging.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.adaptive import AdaptivePlanRevision
from app.models.catalog import CanonicalProduct, ProductCategory, Store
from app.models.household import BudgetAdjustment, BudgetCycle, Household
from app.models.operations import AuditFinding, Receipt, ReceiptAudit
from app.models.planning import Purchase, PurchaseItem, ShoppingPlan, ShoppingPlanVersion
from app.optimization.rescue.budget_calculator import calculate_budget_snapshot
from app.optimization.rescue.models import BudgetInput, ReserveConfig
from app.services.analytics.basket_index import calculate_personal_basket_index, list_personal_baskets
from app.services.analytics.market_trends import get_market_movers
from app.utils.finance import karachi_today, minor_to_pkr_str


def _q2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _resolve_cycle(db: Session, household_id: str, budget_cycle_id: str | None) -> BudgetCycle | None:
    if budget_cycle_id:
        return db.scalar(
            select(BudgetCycle).where(
                BudgetCycle.id == budget_cycle_id,
                BudgetCycle.household_id == household_id,
            )
        )
    return db.scalar(
        select(BudgetCycle)
        .where(BudgetCycle.household_id == household_id, BudgetCycle.status == "active")
        .order_by(BudgetCycle.created_at.desc())
        .limit(1)
    )


def get_confirmed_spending_summary(
    db: Session,
    *,
    household_id: str,
    budget_cycle_id: str | None = None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Return reconciled confirmed spending, category breakdown, utilization, pace, projections, savings, and receipt summary."""
    today = reference_date or karachi_today()
    cycle = _resolve_cycle(db, household_id, budget_cycle_id)

    if cycle is None:
        return {
            "has_active_cycle": False,
            "budget_cycle_id": None,
            "spending": {
                "opening_confirmed_spending_minor": 0,
                "opening_confirmed_spending_pkr": "0.00",
                "recorded_confirmed_purchases_minor": 0,
                "recorded_confirmed_purchases_pkr": "0.00",
                "total_accounted_spending_minor": 0,
                "total_accounted_spending_pkr": "0.00",
                "confirmed_purchase_count": 0,
                "unallocated_historical_spending_minor": 0,
                "unallocated_historical_spending_pkr": "0.00",
            },
            "categories": [],
            "stores": [],
            "daily_series": [],
            "budget_utilization": None,
            "spending_pace": None,
            "future_projection": None,
            "savings_intelligence": {
                "estimated_plan_revision_savings_minor": None,
                "estimated_plan_revision_savings_pkr": None,
                "realized_verified_savings_minor": None,
                "realized_verified_savings_pkr": None,
                "note": "No active budget cycle.",
            },
            "receipt_intelligence": _get_receipt_intelligence(db, household_id),
        }

    # Confirmed adjustments
    adj_minor = int(
        db.scalar(
            select(func.coalesce(func.sum(BudgetAdjustment.adjustment_amount_minor), 0)).where(
                BudgetAdjustment.budget_cycle_id == cycle.id,
                BudgetAdjustment.confirmation_status == "confirmed",
            )
        )
        or 0
    )

    # Confirmed purchases ONLY (never pending/cancelled)
    purchases = db.scalars(
        select(Purchase)
        .where(
            Purchase.household_id == household_id,
            Purchase.budget_cycle_id == cycle.id,
            Purchase.confirmation_status == "confirmed",
        )
        .order_by(Purchase.purchase_date.asc(), Purchase.created_at.asc())
    ).all()

    recorded_purchases_minor = sum(int(p.confirmed_total_minor) for p in purchases)
    opening_minor = int(cycle.opening_spending_minor)
    total_accounted_minor = opening_minor + recorded_purchases_minor

    # Active approved plan (for reserve & projected remaining cost — NEVER counted as spent!)
    active_plan = db.scalar(
        select(ShoppingPlan)
        .where(
            ShoppingPlan.household_id == household_id,
            ShoppingPlan.budget_cycle_id == cycle.id,
            ShoppingPlan.plan_status == "approved",
        )
        .order_by(ShoppingPlan.updated_at.desc())
        .limit(1)
    )
    active_ver = (
        db.get(ShoppingPlanVersion, active_plan.active_version_id)
        if active_plan and active_plan.active_version_id
        else None
    )
    reserve_minor = int(active_ver.protected_reserve_minor) if active_ver else 0

    budget_in = BudgetInput(
        allocated_budget_minor=int(cycle.allocated_budget_minor),
        opening_spending_minor=opening_minor,
        confirmed_adjustments_minor=adj_minor,
        confirmed_purchases_minor=recorded_purchases_minor,
        reserve=(
            ReserveConfig(mode="fixed_pkr", fixed_minor=reserve_minor)
            if reserve_minor > 0
            else ReserveConfig(mode="none")
        ),
        cycle_start_date=cycle.cycle_start_date,
        reset_date=cycle.reset_date,
    )
    snap = calculate_budget_snapshot(budget_in, reference_date=today)

    adjusted_alloc_minor = int(cycle.allocated_budget_minor) + adj_minor
    if adjusted_alloc_minor > 0:
        util_pct = (Decimal(total_accounted_minor) / Decimal(adjusted_alloc_minor)) * Decimal("100")
        util_pct_str: str | None = _q2(util_pct)
    else:
        util_pct_str = None

    # Category, store, and daily breakdowns from confirmed PurchaseItems ONLY
    purchase_ids = [p.id for p in purchases]
    items = (
        db.scalars(select(PurchaseItem).where(PurchaseItem.purchase_id.in_(purchase_ids))).all()
        if purchase_ids
        else []
    )
    items_by_purchase: dict[str, list[PurchaseItem]] = defaultdict(list)
    for it in items:
        items_by_purchase[it.purchase_id].append(it)

    prod_ids = {it.canonical_product_id for it in items if it.canonical_product_id}
    prods = (
        {
            p.id: p
            for p in db.scalars(
                select(CanonicalProduct).where(CanonicalProduct.id.in_(prod_ids))
            ).all()
        }
        if prod_ids
        else {}
    )
    cat_ids = {p.category_id for p in prods.values() if p.category_id}
    cats = (
        {
            c.id: c.canonical_name
            for c in db.scalars(select(ProductCategory).where(ProductCategory.id.in_(cat_ids))).all()
        }
        if cat_ids
        else {}
    )

    store_ids = {p.optional_store_id for p in purchases if p.optional_store_id}
    stores_map = (
        {
            s.id: s.branch_name
            for s in db.scalars(select(Store).where(Store.id.in_(store_ids))).all()
        }
        if store_ids
        else {}
    )

    cat_totals: dict[tuple[str, str], int] = defaultdict(int)
    store_totals: dict[tuple[str, str], int] = defaultdict(int)
    daily_totals: dict[str, int] = defaultdict(int)

    for p in purchases:
        p_items = items_by_purchase.get(p.id, [])
        item_sum = 0
        for it in p_items:
            cost = int(it.actual_cost_minor)
            item_sum += cost
            prod = prods.get(it.canonical_product_id) if it.canonical_product_id else None
            if prod is not None:
                cid = prod.category_id
                cname = cats.get(cid, cid)
            else:
                cid = "uncategorized"
                cname = "Uncategorized"
            cat_totals[(cid, cname)] += cost

        # If a confirmed purchase has a residual difference (e.g., fees or unitemized purchase), reconcile honestly
        residual = int(p.confirmed_total_minor) - item_sum
        if residual > 0:
            cat_totals[("uncategorized", "Uncategorized")] += residual

        sk = p.optional_store_id or "unspecified_store"
        sname = stores_map.get(p.optional_store_id, "Unspecified / Local Shop") if p.optional_store_id else "Unspecified / Local Shop"
        store_totals[(sk, sname)] += int(p.confirmed_total_minor)
        daily_totals[p.purchase_date.isoformat()] += int(p.confirmed_total_minor)

    categories_list = sorted(
        [
            {
                "category_id": cid,
                "category_name": cname,
                "amount_minor": amt,
                "amount_pkr": minor_to_pkr_str(amt),
                "share_of_recorded_purchases_pct": (
                    _q2((Decimal(amt) / Decimal(recorded_purchases_minor)) * Decimal("100"))
                    if recorded_purchases_minor > 0
                    else None
                ),
            }
            for (cid, cname), amt in cat_totals.items()
        ],
        key=lambda x: x["amount_minor"],
        reverse=True,
    )
    reconciled_category_sum = sum(c["amount_minor"] for c in categories_list)

    stores_list = sorted(
        [
            {
                "store_id": sid,
                "store_name": sname,
                "amount_minor": amt,
                "amount_pkr": minor_to_pkr_str(amt),
            }
            for (sid, sname), amt in store_totals.items()
        ],
        key=lambda x: x["amount_minor"],
        reverse=True,
    )

    daily_series = [
        {"date": d, "amount_minor": amt, "amount_pkr": minor_to_pkr_str(amt)}
        for d, amt in sorted(daily_totals.items())
    ]

    # Spending pace with edge-case guards (new cycle, zero elapsed, expired cycle)
    elapsed_days = max(0, (today - cycle.cycle_start_date).days)
    is_expired = today > cycle.reset_date
    avg_accounted_per_day = (
        _q2(Decimal(total_accounted_minor) / Decimal(100) / Decimal(elapsed_days))
        if elapsed_days > 0
        else None
    )
    avg_recorded_per_day = (
        _q2(Decimal(recorded_purchases_minor) / Decimal(100) / Decimal(elapsed_days))
        if elapsed_days > 0
        else None
    )

    # Future cost projection (strictly separated from actual confirmed spending)
    if active_ver is not None:
        est_rem_minor = int(active_ver.estimated_total_minor) + int(active_ver.estimated_additional_cost_minor)
        proj_end_bal_minor = snap.remaining_budget_minor - est_rem_minor
        proj_shortfall_minor = max(0, est_rem_minor - snap.available_planning_minor)
        future_projection: dict[str, Any] = {
            "status": "estimated_from_approved_plan",
            "approved_plan_version_id": active_ver.id,
            "actual_spending_to_date_minor": total_accounted_minor,
            "actual_spending_to_date_pkr": minor_to_pkr_str(total_accounted_minor),
            "estimated_remaining_shopping_cost_minor": est_rem_minor,
            "estimated_remaining_shopping_cost_pkr": minor_to_pkr_str(est_rem_minor),
            "projected_end_of_cycle_balance_minor": proj_end_bal_minor,
            "projected_end_of_cycle_balance_pkr": minor_to_pkr_str(proj_end_bal_minor),
            "protected_reserve_minor": reserve_minor,
            "protected_reserve_pkr": minor_to_pkr_str(reserve_minor),
            "expected_shortfall_minor": proj_shortfall_minor,
            "expected_shortfall_pkr": minor_to_pkr_str(proj_shortfall_minor),
            "note": (
                "Estimated remaining cost comes from your active approved plan and is NOT counted "
                "as actual spending. Future market prices are not forecasted."
            ),
        }
    else:
        future_projection = {
            "status": "no_approved_plan",
            "approved_plan_version_id": None,
            "actual_spending_to_date_minor": total_accounted_minor,
            "actual_spending_to_date_pkr": minor_to_pkr_str(total_accounted_minor),
            "estimated_remaining_shopping_cost_minor": None,
            "estimated_remaining_shopping_cost_pkr": None,
            "projected_end_of_cycle_balance_minor": snap.remaining_budget_minor,
            "projected_end_of_cycle_balance_pkr": snap.remaining_budget_pkr,
            "protected_reserve_minor": reserve_minor,
            "protected_reserve_pkr": minor_to_pkr_str(reserve_minor),
            "expected_shortfall_minor": 0,
            "expected_shortfall_pkr": "0.00",
            "note": "No active approved shopping plan exists for this cycle.",
        }

    # Savings intelligence (strictly separates estimated vs realized, never sums rejected or duplicate versions)
    latest_approved_rev = db.scalar(
        select(AdaptivePlanRevision)
        .where(
            AdaptivePlanRevision.household_id == household_id,
            AdaptivePlanRevision.revision_status == "APPROVED",
        )
        .order_by(AdaptivePlanRevision.resolved_at.desc())
        .limit(1)
    )
    est_rev_savings_minor: int | None = None
    if latest_approved_rev is not None:
        import json

        fin = json.loads(latest_approved_rev.financial_comparison_json or "{}")
        val = fin.get("estimated_savings_minor")
        if isinstance(val, int) and val > 0:
            est_rev_savings_minor = val

    savings_intelligence = {
        "estimated_plan_revision_savings_minor": est_rev_savings_minor,
        "estimated_plan_revision_savings_pkr": (
            minor_to_pkr_str(est_rev_savings_minor) if est_rev_savings_minor is not None else None
        ),
        "realized_verified_savings_minor": None,
        "realized_verified_savings_pkr": None,
        "note": (
            "Estimated plan savings are shown strictly from the latest comparable approved revision "
            "and are NOT realized cash income. Realized verified savings require comparable baseline "
            "and actual purchase evidence."
        ),
    }

    return {
        "has_active_cycle": True,
        "budget_cycle_id": cycle.id,
        "cycle_start_date": cycle.cycle_start_date.isoformat(),
        "reset_date": cycle.reset_date.isoformat(),
        "is_expired": is_expired,
        "spending": {
            "opening_confirmed_spending_minor": opening_minor,
            "opening_confirmed_spending_pkr": minor_to_pkr_str(opening_minor),
            "recorded_confirmed_purchases_minor": recorded_purchases_minor,
            "recorded_confirmed_purchases_pkr": minor_to_pkr_str(recorded_purchases_minor),
            "total_accounted_spending_minor": total_accounted_minor,
            "total_accounted_spending_pkr": minor_to_pkr_str(total_accounted_minor),
            "confirmed_purchase_count": len(purchases),
            "unallocated_historical_spending_minor": opening_minor,
            "unallocated_historical_spending_pkr": minor_to_pkr_str(opening_minor),
            "category_reconciled_total_minor": reconciled_category_sum,
            "category_reconciled_total_pkr": minor_to_pkr_str(reconciled_category_sum),
            "opening_spending_disclosure": (
                "Opening confirmed spending is tracked separately as unallocated historical spending "
                "and is never fabricated into product categories or stores."
            ),
        },
        "categories": categories_list,
        "stores": stores_list,
        "daily_series": daily_series,
        "budget_utilization": {
            "original_allocation_minor": int(cycle.allocated_budget_minor),
            "original_allocation_pkr": minor_to_pkr_str(int(cycle.allocated_budget_minor)),
            "confirmed_adjustments_minor": adj_minor,
            "confirmed_adjustments_pkr": minor_to_pkr_str(adj_minor),
            "adjusted_allocation_minor": adjusted_alloc_minor,
            "adjusted_allocation_pkr": minor_to_pkr_str(adjusted_alloc_minor),
            "total_accounted_spending_minor": total_accounted_minor,
            "total_accounted_spending_pkr": minor_to_pkr_str(total_accounted_minor),
            "actual_remaining_budget_minor": snap.remaining_budget_minor,
            "actual_remaining_budget_pkr": snap.remaining_budget_pkr,
            "protected_reserve_minor": snap.protected_reserve_minor,
            "protected_reserve_pkr": snap.protected_reserve_pkr,
            "available_planning_minor": snap.available_planning_minor,
            "available_planning_pkr": snap.available_planning_pkr,
            "utilization_pct": util_pct_str,
            "is_overspent": snap.is_overspent,
        },
        "spending_pace": {
            "elapsed_days": elapsed_days,
            "remaining_days": snap.days_remaining,
            "is_cycle_expired": is_expired,
            "average_accounted_spending_per_day_pkr": avg_accounted_per_day,
            "average_recorded_purchases_per_day_pkr": avg_recorded_per_day,
            "remaining_daily_planning_allowance_pkr": snap.daily_spendable_pkr,
            "note": (
                "Daily averages are informational pacing indicators across elapsed days, not hard "
                "daily spending caps."
            ),
        },
        "future_projection": future_projection,
        "savings_intelligence": savings_intelligence,
        "receipt_intelligence": _get_receipt_intelligence(db, household_id),
    }


def _get_receipt_intelligence(db: Session, household_id: str) -> dict[str, Any]:
    """Summarize confirmed HaqCheck receipt audits without adding overlapping findings."""
    receipts = db.scalars(
        select(Receipt).where(Receipt.household_id == household_id)
    ).all()
    confirmed_receipts = [r for r in receipts if r.confirmation_status == "confirmed"]

    audits = db.scalars(
        select(ReceiptAudit)
        .join(Receipt, ReceiptAudit.receipt_id == Receipt.id)
        .where(Receipt.household_id == household_id)
    ).all()
    audit_ids = [a.id for a in audits]
    findings = (
        db.scalars(select(AuditFinding).where(AuditFinding.receipt_audit_id.in_(audit_ids))).all()
        if audit_ids
        else []
    )

    arith_minor = sum(
        abs(int(f.discrepancy_minor or 0)) for f in findings if f.layer == "arithmetic" and f.severity != "info"
    )
    shelf_minor = sum(
        abs(int(f.discrepancy_minor or 0)) for f in findings if f.layer == "shelf_price" and f.severity != "info"
    )
    notified_count = sum(
        1 for f in findings if f.layer == "notified_price" and f.severity != "info"
    )
    audits_with_findings = len({f.receipt_audit_id for f in findings if f.severity != "info"})

    return {
        "confirmed_receipt_count": len(confirmed_receipts),
        "audited_receipt_count": len(audits),
        "receipts_with_findings_count": audits_with_findings,
        "arithmetic_discrepancy_minor": arith_minor,
        "arithmetic_discrepancy_pkr": minor_to_pkr_str(arith_minor),
        "shelf_price_discrepancy_minor": shelf_minor,
        "shelf_price_discrepancy_pkr": minor_to_pkr_str(shelf_minor),
        "verified_notified_price_findings_count": notified_count,
        "note": (
            "Discrepancy layers are reported separately and never summed into one combined figure "
            "or labeled as recovered money. PBS statistical differences are excluded from overcharge findings."
        ),
    }


def generate_household_insights(
    db: Session,
    *,
    household_id: str,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Generate deterministic rule-based insights grounded strictly in calculated analytics."""
    hh = db.get(Household, household_id)
    city_id = (hh.city_id if hh and hh.city_id else "lahore")
    insights: list[dict[str, Any]] = []

    spending = get_confirmed_spending_summary(db, household_id=household_id, reference_date=reference_date)
    util = spending.get("budget_utilization")
    if util and util.get("utilization_pct") is not None:
        pct_val = Decimal(util["utilization_pct"])
        sev = "warning" if pct_val >= Decimal("80") else "info"
        insights.append(
            {
                "category": "budget_utilization",
                "severity": sev,
                "message": (
                    f"Your accounted grocery spending (PKR {util['total_accounted_spending_pkr']}) "
                    f"accounts for {util['utilization_pct']}% of your adjusted allocation "
                    f"(PKR {util['adjusted_allocation_pkr']}), leaving PKR {util['actual_remaining_budget_pkr']} remaining."
                ),
            }
        )

    # Pending adaptive review insight
    open_rev = db.scalar(
        select(AdaptivePlanRevision)
        .where(
            AdaptivePlanRevision.household_id == household_id,
            AdaptivePlanRevision.revision_status.in_(("PROPOSED", "AWAITING_APPROVAL")),
        )
        .order_by(AdaptivePlanRevision.created_at.desc())
        .limit(1)
    )
    if open_rev is not None:
        insights.append(
            {
                "category": "adaptive_plan",
                "severity": "action_required",
                "message": f"Your current approved shopping plan requires review ({open_rev.plan_evaluation_status}).",
            }
        )

    # Personal basket inflation insight (latest basket)
    baskets = list_personal_baskets(db, household_id=household_id)
    if baskets:
        b_idx = calculate_personal_basket_index(db, household_id=household_id, basket_id=baskets[0]["id"])
        cov = b_idx["coverage"]
        if not cov["is_complete_coverage"]:
            insights.append(
                {
                    "category": "basket_coverage",
                    "severity": "warning",
                    "message": (
                        f"Your personal basket '{b_idx['basket_name']}' has incomplete price coverage "
                        f"({cov['matched_item_count']} of {cov['total_item_count']} items, {cov['coverage_pct']}%)."
                    ),
                }
            )
        elif b_idx["contributions"]:
            top = b_idx["contributions"][0]
            if top["cost_change_minor"] != 0:
                verb = "added" if top["cost_change_minor"] > 0 else "reduced"
                insights.append(
                    {
                        "category": "personal_inflation",
                        "severity": "info",
                        "message": (
                            f"{top['product_name']} {verb} PKR {minor_to_pkr_str(abs(top['cost_change_minor']))} "
                            f"to your personal basket '{b_idx['basket_name']}' "
                            f"(overall personal basket inflation: {b_idx['full_basket']['personal_inflation_display']}%)."
                        ),
                    }
                )

    # Top authentic market mover insight
    movers = get_market_movers(db, city_id=city_id, price_kind="PBS_AVERAGE", limit=1)
    if movers["increases"]:
        m = movers["increases"][0]
        insights.append(
            {
                "category": "market_mover",
                "severity": "info",
                "message": (
                    f"Largest PBS average increase in {movers['city_name']} ({movers['baseline_date']} to "
                    f"{movers['current_date']}): {m['product_name']} rose by PKR {m['absolute_change_pkr']} "
                    f"(+{m['percentage_change_display']}%)."
                ),
            }
        )

    return {
        "source": "deterministic_rules",
        "city_id": city_id,
        "insight_count": len(insights),
        "insights": insights,
    }
