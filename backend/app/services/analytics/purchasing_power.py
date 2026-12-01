"""Deterministic Purchasing Power Analysis (Sections 16 & 40).

Strictly distinguishes:
- Basket price inflation: (current - baseline) / baseline * 100  (e.g. 5000 -> 5500 = +10.00%)
- Fixed-budget purchasing power: baseline / current * 100         (e.g. 5000 / 5500 = 90.91%)
- Purchasing power loss: 100 - (baseline / current * 100)         (e.g. 9.09%)
Never presents price inflation and purchasing power loss as equal!
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.utils.finance import minor_to_pkr_str


def _q2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _q4(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def calculate_purchasing_power(
    *,
    baseline_basket_minor: int,
    current_basket_minor: int,
    fixed_budget_minor: int | None = None,
) -> dict[str, Any]:
    """Compute exact fixed-basket purchasing power indicators with zero-division guards."""
    if baseline_basket_minor <= 0 or current_basket_minor <= 0:
        return {
            "available": False,
            "baseline_basket_minor": baseline_basket_minor,
            "current_basket_minor": current_basket_minor,
            "additional_funds_required_minor": None,
            "additional_funds_required_pkr": None,
            "basket_inflation_pct": None,
            "basket_inflation_display": None,
            "purchasing_power_pct": None,
            "purchasing_power_display": None,
            "purchasing_power_change_pct": None,
            "purchasing_power_loss_pct": None,
            "purchasing_power_loss_display": None,
            "baskets_affordable_at_baseline": None,
            "baskets_affordable_now": None,
            "note": "Purchasing power requires positive baseline and current comparable basket costs.",
        }

    base_d = Decimal(baseline_basket_minor)
    curr_d = Decimal(current_basket_minor)

    additional_minor = current_basket_minor - baseline_basket_minor
    inflation_pct = ((curr_d - base_d) / base_d) * Decimal("100")
    pp_pct = (base_d / curr_d) * Decimal("100")
    pp_change_pct = pp_pct - Decimal("100")  # negative when prices rise
    pp_loss_pct = Decimal("100") - pp_pct    # positive when prices rise

    eff_budget_minor = fixed_budget_minor if fixed_budget_minor is not None else baseline_basket_minor
    budget_d = Decimal(eff_budget_minor)
    baskets_base = (budget_d / base_d) if eff_budget_minor >= 0 else None
    baskets_now = (budget_d / curr_d) if eff_budget_minor >= 0 else None

    return {
        "available": True,
        "baseline_basket_minor": baseline_basket_minor,
        "baseline_basket_pkr": minor_to_pkr_str(baseline_basket_minor),
        "current_basket_minor": current_basket_minor,
        "current_basket_pkr": minor_to_pkr_str(current_basket_minor),
        "fixed_budget_minor": eff_budget_minor,
        "fixed_budget_pkr": minor_to_pkr_str(eff_budget_minor),
        "additional_funds_required_minor": additional_minor,
        "additional_funds_required_pkr": minor_to_pkr_str(additional_minor),
        "basket_inflation_pct": _q4(inflation_pct),
        "basket_inflation_display": _q2(inflation_pct),
        "purchasing_power_pct": _q4(pp_pct),
        "purchasing_power_display": _q2(pp_pct),
        "purchasing_power_change_pct": _q4(pp_change_pct),
        "purchasing_power_loss_pct": _q4(pp_loss_pct),
        "purchasing_power_loss_display": _q2(pp_loss_pct),
        "baskets_affordable_at_baseline": _q4(baskets_base) if baskets_base is not None else None,
        "baskets_affordable_now": _q4(baskets_now) if baskets_now is not None else None,
        "note": (
            "Analytical indicator only: a price increase of X% corresponds to a purchasing power "
            "reduction of X/(100+X)%, not X%. Fractional basket ratios do not guarantee fractional "
            "retail package availability — use MartCompare for executable whole-package plans."
        ),
    }
