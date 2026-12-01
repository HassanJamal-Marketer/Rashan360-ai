"""Deterministic salary-cycle budget, daily allowance, and emergency reserve calculator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from app.optimization.rescue.models import BudgetInput, BudgetSnapshot, ReserveConfig
from app.utils.finance import (
    compute_daily_allowance_minor,
    compute_remaining_budget_minor,
    karachi_today,
    minor_to_pkr_str,
)


def calculate_protected_reserve_minor(
    reserve: ReserveConfig,
    *,
    remaining_budget_minor: int,
    allocated_budget_minor: int,
) -> int:
    """Calculate frozen emergency reserve in integer paisa using ROUND_HALF_UP."""
    if reserve.mode == "none":
        return 0
    if reserve.mode == "fixed_pkr":
        return max(0, int(reserve.fixed_minor))
    # percentage mode
    base = (
        allocated_budget_minor
        if reserve.percentage_base == "allocated_budget"
        else max(0, remaining_budget_minor)
    )
    raw = (Decimal(base) * reserve.percentage) / Decimal("100")
    return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate_budget_snapshot(
    budget: BudgetInput,
    *,
    reference_date: date | None = None,
) -> BudgetSnapshot:
    """Compute exact remaining budget, protected reserve, available planning balance, and daily allowances."""
    today = reference_date or karachi_today()
    warnings: list[str] = []

    remaining = compute_remaining_budget_minor(
        budget.allocated_budget_minor,
        budget.confirmed_adjustments_minor,
        budget.opening_spending_minor,
        budget.confirmed_purchases_minor,
    )

    reserve_minor = calculate_protected_reserve_minor(
        budget.reserve,
        remaining_budget_minor=remaining,
        allocated_budget_minor=budget.allocated_budget_minor,
    )
    available = remaining - reserve_minor
    max_affordable = max(0, available)

    # Salary-cycle days remaining (Asia/Karachi): includes today, excludes reset_date
    days_remaining = 0
    if budget.reset_date is not None:
        delta = (budget.reset_date - today).days
        if delta < 0:
            warnings.append(
                f"Budget reset date ({budget.reset_date.isoformat()}) is in the past; set a new cycle reset date."
            )
            days_remaining = 0
        else:
            days_remaining = delta
    elif budget.custom_planning_days is not None:
        days_remaining = budget.custom_planning_days
    else:
        warnings.append("No reset date or planning period provided; daily allowance cannot be computed.")

    daily_allow: int | None = None
    daily_spendable: int | None = None
    if days_remaining > 0:
        daily_allow = compute_daily_allowance_minor(remaining, days_remaining)
        daily_spendable = compute_daily_allowance_minor(available, days_remaining)
    elif budget.reset_date is not None and budget.reset_date == today:
        warnings.append("Zero days remaining until budget reset; daily allowance is not divided by zero.")

    if remaining < 0:
        warnings.append(
            f"Household budget is overspent by PKR {minor_to_pkr_str(abs(remaining))}."
        )

    return BudgetSnapshot(
        allocated_budget_minor=budget.allocated_budget_minor,
        opening_spending_minor=budget.opening_spending_minor,
        confirmed_adjustments_minor=budget.confirmed_adjustments_minor,
        confirmed_purchases_minor=budget.confirmed_purchases_minor,
        remaining_budget_minor=remaining,
        remaining_budget_pkr=minor_to_pkr_str(remaining),
        protected_reserve_minor=reserve_minor,
        protected_reserve_pkr=minor_to_pkr_str(reserve_minor),
        available_planning_minor=available,
        available_planning_pkr=minor_to_pkr_str(available),
        max_affordable_new_spending_minor=max_affordable,
        days_remaining=days_remaining,
        daily_allowance_minor=daily_allow,
        daily_allowance_pkr=minor_to_pkr_str(daily_allow) if daily_allow is not None else None,
        daily_spendable_minor=daily_spendable,
        daily_spendable_pkr=minor_to_pkr_str(daily_spendable) if daily_spendable is not None else None,
        is_overspent=(remaining < 0),
        reset_date=budget.reset_date,
        warnings=warnings,
    )
