"""Group 4: Shopping Optimization ADK tools (CALCULATE / CREATE_PROPOSAL).

Directly invokes the deterministic MartCompare and Rashan Rescue engines.
Never reproduces optimizer arithmetic inside the LLM prompt and never deducts budget.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import func, select

from app.models.household import BudgetAdjustment, BudgetCycle, HouseholdPreference
from app.models.operations import GroceryRequirement, PantryItem
from app.models.planning import Purchase
from app.optimization.models import BasketComparisonRequest, BasketItemRequest
from app.optimization.rescue.models import (
    BudgetInput,
    PantryItemInput,
    RescueOptimizeRequest,
    RescueRequirementInput,
)
from app.services.martcompare_service import compare_baskets as _compare_baskets
from app.services.rashan_rescue_service import optimize_grocery_basket as _optimize_rescue
from app.tools.context import ToolExecutionContext
from app.utils.finance import karachi_today


def build_optimization_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Create deterministic MartCompare & Rashan Rescue ADK tools."""

    def _build_rescue_request(
        protected_reserve_pkr: float = 500.0,
        maximum_stores: int = 2,
    ) -> tuple[RescueOptimizeRequest | None, list[str]]:
        hh = ctx.get_household()
        pref = ctx.db.get(HouseholdPreference, hh.id)
        cycle = ctx.db.scalar(
            select(BudgetCycle)
            .where(BudgetCycle.household_id == hh.id, BudgetCycle.status == "active")
            .order_by(BudgetCycle.created_at.desc())
        )
        reqs = ctx.db.scalars(
            select(GroceryRequirement).where(GroceryRequirement.household_id == hh.id)
        ).all()
        pantry = ctx.db.scalars(
            select(PantryItem).where(PantryItem.household_id == hh.id)
        ).all()

        missing: list[str] = []
        if not hh.city_id:
            missing.append("city_id")
        if cycle is None:
            missing.append("active_budget_cycle")
        if not reqs:
            missing.append("grocery_requirements")
        if missing:
            return None, missing

        assert cycle is not None and hh.city_id is not None
        adj_sum = int(
            ctx.db.scalar(
                select(func.coalesce(func.sum(BudgetAdjustment.adjustment_amount_minor), 0)).where(
                    BudgetAdjustment.budget_cycle_id == cycle.id,
                    BudgetAdjustment.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        purch_sum = int(
            ctx.db.scalar(
                select(func.coalesce(func.sum(Purchase.confirmed_total_minor), 0)).where(
                    Purchase.budget_cycle_id == cycle.id,
                    Purchase.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        reserve_minor = max(0, int(round(protected_reserve_pkr * 100)))
        req_inputs = [
            RescueRequirementInput(
                product_id=r.canonical_product_id or r.original_product_name.lower(),
                required_quantity=Decimal(r.required_quantity),
                unit=r.unit,
                priority=r.priority,
                allow_substitution=r.substitution_allowed,
            )
            for r in reqs
        ]
        pantry_inputs = [
            PantryItemInput(
                product_id=p.canonical_product_id or p.original_product_name.lower(),
                available_quantity=Decimal(p.available_quantity),
                unit=p.unit,
                expiry_date=p.optional_expiry_date,
            )
            for p in pantry
        ]

        return (
            RescueOptimizeRequest(
                city_id=hh.city_id,
                household_size=hh.household_size,
                budget=BudgetInput(
                    allocated_budget_minor=cycle.allocated_budget_minor,
                    opening_spending_minor=cycle.opening_spending_minor,
                    confirmed_adjustments_minor=adj_sum,
                    confirmed_purchases_minor=purch_sum,
                    protected_reserve_minor=reserve_minor,
                    cycle_start_date=cycle.cycle_start_date,
                    reset_date=cycle.reset_date,
                ),
                pantry=pantry_inputs,
                requirements=req_inputs,
                maximum_stores=max(1, min(5, maximum_stores or (pref.maximum_stores if pref else 2))),
                shopping_method="IN_STORE",
                allow_unknown_stock=True,
                allow_conditional_offers=False,
            ),
            [],
        )

    def optimize_grocery_basket(
        protected_reserve_pkr: float = 500.0,
        maximum_stores: int = 2,
        save_proposal: bool = True,
    ) -> dict[str, Any]:
        """Run the deterministic Rashan Rescue budget optimizer for the household's remaining salary cycle, analyzing affordability, shortfall, and alternative scenarios.

        Args:
            protected_reserve_pkr: Emergency reserve in PKR to protect (default 500.0).
            maximum_stores: Maximum number of stores to split the basket across (1-5).
            save_proposal: If true, saves an unapproved draft proposal version (never deducts budget).
        """

        def _run() -> dict[str, Any]:
            req, missing = _build_rescue_request(
                protected_reserve_pkr=protected_reserve_pkr,
                maximum_stores=maximum_stores,
            )
            if req is None:
                return {
                    "status": "INSUFFICIENT_HOUSEHOLD_DATA",
                    "missing_fields": missing,
                    "message": f"Cannot optimize shopping plan because required household data is missing: {', '.join(missing)}.",
                }

            plan = _optimize_rescue(
                req,
                db=ctx.db,
                household_id=ctx.household_id,
                reference_date=karachi_today(),
                persist=save_proposal,
            )
            dumped = plan.model_dump(mode="json")
            summary_card = {
                "plan_id": dumped.get("plan_id"),
                "plan_version_id": dumped.get("plan_version_id"),
                "affordability_status": dumped.get("affordability_status"),
                "completeness_status": dumped.get("completeness_status"),
                "solver_status": dumped.get("solver_status"),
                "essential_coverage_pct": dumped.get("essential_coverage_pct"),
                "cash_flow": dumped.get("cash_flow"),
                "shortfall": dumped.get("shortfall"),
                "scenarios": dumped.get("scenarios", [])[:3],
                "missing_products": dumped.get("missing_products", []),
                "deferred_requirements": dumped.get("deferred_requirements", []),
            }
            ctx.add_card("shopping_plan", "Rashan Rescue Plan Optimization", summary_card)
            return summary_card

        return ctx.execute_tracked(
            "optimize_grocery_basket",
            _run,
            summary_builder=lambda r: (
                f"Optimized grocery basket: affordability={r.get('affordability_status')}, "
                f"essential_coverage={r.get('essential_coverage_pct')}%, "
                f"proposed_cost=PKR {r.get('cash_flow', {}).get('proposed_shopping_cost_pkr') if isinstance(r.get('cash_flow'), dict) else 'N/A'}."
                if r.get("affordability_status")
                else f"Optimization paused: missing {r.get('missing_fields')}"
            ),
        )

    def compare_baskets(maximum_stores: int = 2) -> dict[str, Any]:
        """Run the deterministic MartCompare multi-store basket comparison across eligible offers for the household's grocery requirements."""

        def _run() -> dict[str, Any]:
            hh = ctx.get_household()
            reqs = ctx.db.scalars(
                select(GroceryRequirement).where(GroceryRequirement.household_id == hh.id)
            ).all()
            if not hh.city_id or not reqs:
                return {
                    "status": "INSUFFICIENT_DATA",
                    "missing_fields": [f for f, ok in (("city_id", bool(hh.city_id)), ("grocery_requirements", bool(reqs))) if not ok],
                    "message": "Household city and at least one grocery requirement are needed to compare baskets.",
                }

            cmp_req = BasketComparisonRequest(
                city_id=hh.city_id,
                items=[
                    BasketItemRequest(
                        product_id=r.canonical_product_id or r.original_product_name.lower(),
                        quantity=Decimal(r.required_quantity),
                        unit=r.unit,
                        allow_substitution=r.substitution_allowed,
                    )
                    for r in reqs
                ],
                maximum_stores=max(1, min(5, maximum_stores)),
                shopping_method="IN_STORE",
                convenience_tolerance_minor=15000,
                allow_unknown_stock=True,
                allow_conditional_offers=False,
            )
            res = _compare_baskets(
                ctx.db,
                cmp_req,
                household_id=ctx.household_id,
                persist_snapshot=False,
            )
            dumped = res.model_dump(mode="json")
            out = {
                "city_id": hh.city_id,
                "recommended_strategy": dumped.get("recommended_strategy"),
                "data_freshness": dumped.get("data_freshness"),
                "single_store": {
                    "solver_status": dumped["single_store"]["solver_status"],
                    "estimated_total_pkr": dumped["single_store"].get("estimated_total_pkr"),
                    "coverage": dumped["single_store"].get("coverage"),
                },
                "multi_store": {
                    "solver_status": dumped["multi_store"]["solver_status"],
                    "estimated_total_pkr": dumped["multi_store"].get("estimated_total_pkr"),
                    "coverage": dumped["multi_store"].get("coverage"),
                },
                "balanced": {
                    "solver_status": dumped["balanced"]["solver_status"],
                    "estimated_total_pkr": dumped["balanced"].get("estimated_total_pkr"),
                    "coverage": dumped["balanced"].get("coverage"),
                },
                "savings": dumped.get("savings"),
            }
            ctx.add_card("basket_comparison", "MartCompare Basket Comparison", out)
            return out

        return ctx.execute_tracked(
            "compare_baskets",
            _run,
            summary_builder=lambda r: (
                f"Compared eligible grocery baskets in {r.get('city_id')}: recommended={r.get('recommended_strategy')}."
                if r.get("recommended_strategy")
                else "Basket comparison requires city and grocery requirements."
            ),
        )

    return [optimize_grocery_basket, compare_baskets]
