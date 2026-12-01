"""Group 1: Household Intelligence ADK tools (READ_ONLY / CALCULATE).

Every tool resolves household identity exclusively from server-side ToolExecutionContext.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import func, select

from app.models.household import BudgetAdjustment, BudgetCycle, HouseholdPreference
from app.models.operations import GroceryRequirement, PantryItem
from app.models.planning import Purchase, ShoppingPlan
from app.optimization.rescue.budget_calculator import calculate_budget_snapshot
from app.optimization.rescue.models import BudgetInput, PantryItemInput, RescueRequirementInput
from app.optimization.rescue.pantry_allocator import allocate_pantry_to_requirements
from app.tools.context import ToolExecutionContext
from app.utils.finance import karachi_today, minor_to_pkr_str


def build_household_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Create session-bound household intelligence tools for Google ADK."""

    def _active_cycle() -> BudgetCycle | None:
        return ctx.db.scalar(
            select(BudgetCycle)
            .where(BudgetCycle.household_id == ctx.household_id, BudgetCycle.status == "active")
            .order_by(BudgetCycle.created_at.desc())
        )

    def _budget_dict(cycle: BudgetCycle, protected_reserve_minor: int = 0) -> dict[str, Any]:
        adj_sum = (
            ctx.db.scalar(
                select(func.coalesce(func.sum(BudgetAdjustment.adjustment_amount_minor), 0)).where(
                    BudgetAdjustment.budget_cycle_id == cycle.id,
                    BudgetAdjustment.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        purch_sum = (
            ctx.db.scalar(
                select(func.coalesce(func.sum(Purchase.confirmed_total_minor), 0)).where(
                    Purchase.budget_cycle_id == cycle.id,
                    Purchase.confirmation_status == "confirmed",
                )
            )
            or 0
        )
        snap = calculate_budget_snapshot(
            BudgetInput(
                allocated_budget_minor=cycle.allocated_budget_minor,
                opening_spending_minor=cycle.opening_spending_minor,
                confirmed_adjustments_minor=int(adj_sum),
                confirmed_purchases_minor=int(purch_sum),
                protected_reserve_minor=protected_reserve_minor,
                cycle_start_date=cycle.cycle_start_date,
                reset_date=cycle.reset_date,
            ),
            reference_date=karachi_today(),
        )
        return {
            "budget_cycle_id": cycle.id,
            "cycle_start_date": cycle.cycle_start_date.isoformat(),
            "reset_date": cycle.reset_date.isoformat(),
            "allocated_budget_pkr": minor_to_pkr_str(snap.allocated_budget_minor),
            "opening_spending_pkr": minor_to_pkr_str(snap.opening_spending_minor),
            "confirmed_adjustments_pkr": minor_to_pkr_str(snap.confirmed_adjustments_minor),
            "confirmed_purchases_pkr": minor_to_pkr_str(snap.confirmed_purchases_minor),
            "remaining_budget_minor": snap.remaining_budget_minor,
            "remaining_budget_pkr": snap.remaining_budget_pkr,
            "protected_reserve_pkr": snap.protected_reserve_pkr,
            "available_planning_pkr": snap.available_planning_pkr,
            "days_remaining": snap.days_remaining,
            "daily_allowance_pkr": snap.daily_allowance_pkr,
            "is_overspent": snap.is_overspent,
            "warnings": snap.warnings,
            "currency": cycle.currency,
        }

    def get_household_state() -> dict[str, Any]:
        """Retrieve the authenticated household's profile, city, active budget summary, pantry count, and requirements count."""

        def _run() -> dict[str, Any]:
            hh = ctx.get_household()
            pref = ctx.db.get(HouseholdPreference, hh.id)
            cycle = _active_cycle()
            pantry_cnt = (
                ctx.db.scalar(
                    select(func.count()).select_from(PantryItem).where(PantryItem.household_id == hh.id)
                )
                or 0
            )
            req_cnt = (
                ctx.db.scalar(
                    select(func.count())
                    .select_from(GroceryRequirement)
                    .where(GroceryRequirement.household_id == hh.id)
                )
                or 0
            )
            active_plan = ctx.db.scalar(
                select(ShoppingPlan)
                .where(ShoppingPlan.household_id == hh.id, ShoppingPlan.plan_status == "approved")
                .order_by(ShoppingPlan.updated_at.desc())
            )
            missing: list[str] = []
            if not hh.city_id:
                missing.append("city_id")
            if cycle is None:
                missing.append("active_budget_cycle")
            if int(req_cnt) == 0:
                missing.append("grocery_requirements")

            budget_data = _budget_dict(cycle) if cycle else None
            if budget_data:
                ctx.add_card("budget_summary", "Household Budget Summary", budget_data)

            return {
                "city_id": hh.city_id,
                "household_size": hh.household_size,
                "preferred_language": hh.preferred_language,
                "preferred_currency": hh.preferred_currency,
                "maximum_stores": pref.maximum_stores if pref else 2,
                "allow_substitutions": pref.allow_substitutions if pref else True,
                "budget": budget_data,
                "pantry_item_count": int(pantry_cnt),
                "grocery_requirement_count": int(req_cnt),
                "has_approved_plan": active_plan is not None,
                "approved_plan_id": active_plan.id if active_plan else None,
                "household_state_hash": ctx.compute_household_state_hash(),
                "missing_fields": missing,
            }

        return ctx.execute_tracked(
            "get_household_state",
            _run,
            summary_builder=lambda r: (
                f"Read household state (city={r.get('city_id')}, "
                f"remaining=PKR {r['budget']['remaining_budget_pkr'] if r.get('budget') else 'none'}, "
                f"requirements={r.get('grocery_requirement_count')})."
            ),
        )

    def get_remaining_budget(protected_reserve_pkr: float = 0.0) -> dict[str, Any]:
        """Get the household's exact remaining salary-cycle grocery budget, days remaining, and daily allowance."""

        def _run() -> dict[str, Any]:
            cycle = _active_cycle()
            if cycle is None:
                return {
                    "has_active_budget": False,
                    "missing_fields": ["active_budget_cycle"],
                    "message": "No active grocery budget cycle is configured yet.",
                }
            reserve_minor = max(0, int(round(protected_reserve_pkr * 100)))
            data = _budget_dict(cycle, protected_reserve_minor=reserve_minor)
            ctx.add_card("budget_summary", "Remaining Grocery Budget", data)
            return {"has_active_budget": True, **data}

        return ctx.execute_tracked(
            "get_remaining_budget",
            _run,
            summary_builder=lambda r: (
                f"Checked remaining budget: PKR {r.get('remaining_budget_pkr')} ({r.get('days_remaining')} days left)."
                if r.get("has_active_budget")
                else "Checked budget: no active budget cycle configured."
            ),
        )

    def get_pantry_inventory() -> dict[str, Any]:
        """List confirmed household pantry items with quantities, units, and optional expiry dates."""

        def _run() -> dict[str, Any]:
            rows = ctx.db.scalars(
                select(PantryItem)
                .where(PantryItem.household_id == ctx.household_id)
                .order_by(PantryItem.last_confirmed_at.desc())
            ).all()
            return {
                "count": len(rows),
                "items": [
                    {
                        "id": r.id,
                        "product_name": r.original_product_name,
                        "canonical_product_id": r.canonical_product_id,
                        "available_quantity": str(Decimal(r.available_quantity).normalize()),
                        "unit": r.unit,
                        "optional_expiry_date": (
                            r.optional_expiry_date.isoformat() if r.optional_expiry_date else None
                        ),
                    }
                    for r in rows
                ],
            }

        return ctx.execute_tracked(
            "get_pantry_inventory",
            _run,
            summary_builder=lambda r: f"Retrieved {r.get('count', 0)} pantry inventory item(s).",
        )

    def get_grocery_requirements() -> dict[str, Any]:
        """List the household's confirmed grocery requirements with quantities, units, and priorities."""

        def _run() -> dict[str, Any]:
            rows = ctx.db.scalars(
                select(GroceryRequirement).where(
                    GroceryRequirement.household_id == ctx.household_id
                )
            ).all()
            return {
                "count": len(rows),
                "requirements": [
                    {
                        "id": r.id,
                        "product_name": r.original_product_name,
                        "canonical_product_id": r.canonical_product_id,
                        "required_quantity": str(Decimal(r.required_quantity).normalize()),
                        "unit": r.unit,
                        "priority": r.priority,
                        "substitution_allowed": r.substitution_allowed,
                    }
                    for r in rows
                ],
            }

        return ctx.execute_tracked(
            "get_grocery_requirements",
            _run,
            summary_builder=lambda r: f"Retrieved {r.get('count', 0)} grocery requirement(s).",
        )

    def calculate_net_requirements() -> dict[str, Any]:
        """Deterministically subtract usable, non-expired pantry stock from grocery requirements without double-counting."""

        def _run() -> dict[str, Any]:
            reqs = ctx.db.scalars(
                select(GroceryRequirement).where(
                    GroceryRequirement.household_id == ctx.household_id
                )
            ).all()
            pantry = ctx.db.scalars(
                select(PantryItem).where(PantryItem.household_id == ctx.household_id)
            ).all()
            req_entries = [
                RescueRequirementInput(
                    product_id=r.canonical_product_id or r.original_product_name.lower(),
                    required_quantity=Decimal(r.required_quantity),
                    unit=r.unit,
                    priority=r.priority,
                    allow_substitution=r.substitution_allowed,
                )
                for r in reqs
            ]
            pantry_entries = [
                PantryItemInput(
                    product_id=p.canonical_product_id or p.original_product_name.lower(),
                    available_quantity=Decimal(p.available_quantity),
                    unit=p.unit,
                    expiry_date=p.optional_expiry_date,
                )
                for p in pantry
            ]
            net_items, warnings = allocate_pantry_to_requirements(
                req_entries, pantry_entries, reference_date=karachi_today()
            )
            return {
                "net_requirements": [
                    {
                        "product_id": n.product_id,
                        "required_quantity": str(n.required_quantity.normalize()),
                        "pantry_allocated_quantity": str(n.pantry_allocated_quantity.normalize()),
                        "net_purchase_quantity": str(n.net_purchase_quantity.normalize()),
                        "unit": n.unit,
                        "priority": n.priority,
                    }
                    for n in net_items
                ],
                "pantry_warnings": warnings,
            }

        return ctx.execute_tracked(
            "calculate_net_requirements",
            _run,
            summary_builder=lambda r: (
                f"Calculated net grocery requirements for {len(r.get('net_requirements', []))} item(s) after pantry allocation."
            ),
        )

    def get_confirmed_purchase_summary() -> dict[str, Any]:
        """Summarize confirmed grocery purchases recorded in the household's active budget cycle."""

        def _run() -> dict[str, Any]:
            cycle = _active_cycle()
            stmt = select(Purchase).where(
                Purchase.household_id == ctx.household_id,
                Purchase.confirmation_status == "confirmed",
            )
            if cycle:
                stmt = stmt.where(Purchase.budget_cycle_id == cycle.id)
            rows = ctx.db.scalars(stmt.order_by(Purchase.purchase_date.desc()).limit(25)).all()
            total_minor = sum(r.confirmed_total_minor for r in rows)
            return {
                "purchase_count": len(rows),
                "total_confirmed_spending_minor": total_minor,
                "total_confirmed_spending_pkr": minor_to_pkr_str(total_minor),
                "recent_purchases": [
                    {
                        "id": r.id,
                        "purchase_date": r.purchase_date.isoformat(),
                        "confirmed_total_pkr": minor_to_pkr_str(r.confirmed_total_minor),
                        "optional_receipt_id": r.optional_receipt_id,
                    }
                    for r in rows[:10]
                ],
            }

        return ctx.execute_tracked(
            "get_confirmed_purchase_summary",
            _run,
            summary_builder=lambda r: (
                f"Loaded {r.get('purchase_count', 0)} confirmed purchase(s) totaling PKR {r.get('total_confirmed_spending_pkr', '0.00')}."
            ),
        )

    return [
        get_household_state,
        get_remaining_budget,
        get_pantry_inventory,
        get_grocery_requirements,
        calculate_net_requirements,
        get_confirmed_purchase_summary,
    ]
