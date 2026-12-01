"""Deterministic ShortfallAnalyzer distinguishing budget shortfall from missing offers or unknown costs."""

from __future__ import annotations

from app.optimization.models import StrategyResult
from app.optimization.rescue.models import BudgetSnapshot, ShortfallAnalysis
from app.utils.finance import minor_to_pkr_str


def analyze_shortfall(
    *,
    budget_snapshot: BudgetSnapshot,
    essential_basket: StrategyResult | None,
) -> ShortfallAnalysis:
    """Analyze whether essential minimums exceed available planning balance or fail due to missing data/costs."""
    avail = budget_snapshot.max_affordable_new_spending_minor
    hyp_avail = max(0, budget_snapshot.remaining_budget_minor)

    if essential_basket is None:
        return ShortfallAnalysis(
            has_shortfall=False,
            shortfall_type="NONE",
            minimum_essential_cost_minor=0,
            available_planning_minor=avail,
            estimated_shortfall_minor=0,
            estimated_shortfall_pkr="0.00",
            hypothetical_reserve_release_available_minor=hyp_avail,
            shortfall_after_reserve_release_minor=0,
            shortfall_after_reserve_release_pkr="0.00",
            explanation="No net essential purchases required after pantry deduction.",
        )

    causes: list[str] = []
    has_missing = not essential_basket.coverage.is_complete_basket
    has_unknown_cost = essential_basket.estimated_total_minor is None

    if has_missing:
        missing_names = ", ".join(m.product_id for m in essential_basket.missing_products)
        causes.append(f"Missing eligible offers for essential items: {missing_names}.")
    if has_unknown_cost:
        causes.append(
            f"Unknown additional shopping costs ({', '.join(essential_basket.unknown_cost_fields)})."
        )

    est_cost = (
        essential_basket.estimated_total_minor
        if essential_basket.estimated_total_minor is not None
        else essential_basket.product_subtotal_minor
    )
    shortfall_minor = max(0, est_cost - avail)
    shortfall_after_release = max(0, est_cost - hyp_avail)

    if shortfall_minor > 0:
        causes.append(
            f"Minimum essential cost (PKR {minor_to_pkr_str(est_cost)}) exceeds available planning budget "
            f"(PKR {minor_to_pkr_str(avail)}) by PKR {minor_to_pkr_str(shortfall_minor)}."
        )

    if shortfall_minor > 0 and (has_missing or has_unknown_cost):
        stype = "MIXED"
    elif shortfall_minor > 0:
        stype = "BUDGET_SHORTFALL"
    elif has_missing:
        stype = "MISSING_OFFERS"
    elif has_unknown_cost:
        stype = "UNKNOWN_COSTS"
    else:
        stype = "NONE"

    has_shortfall = shortfall_minor > 0
    if stype == "NONE":
        expl = "All confirmed essential minimum requirements fit within your available planning budget."
    elif stype == "BUDGET_SHORTFALL":
        expl = (
            f"Budget shortfall of PKR {minor_to_pkr_str(shortfall_minor)} against your available planning "
            f"budget (PKR {minor_to_pkr_str(avail)}). "
            + (
                f"Hypothetically releasing your PKR {budget_snapshot.protected_reserve_pkr} protected reserve "
                f"would reduce the shortfall to PKR {minor_to_pkr_str(shortfall_after_release)} "
                "(requires explicit approval; reserve is never released automatically)."
                if budget_snapshot.protected_reserve_minor > 0
                else ""
            )
        )
    elif stype == "MISSING_OFFERS":
        expl = (
            "Essential items could not be fully priced due to missing eligible retailer or Kiryana offers "
            "(this is a data coverage gap, not necessarily a cash shortfall)."
        )
    elif stype == "UNKNOWN_COSTS":
        expl = (
            f"Essential groceries subtotal is PKR {minor_to_pkr_str(essential_basket.product_subtotal_minor)}, "
            "but additional delivery/travel costs are unknown so affordability cannot be guaranteed."
        )
    else:
        expl = " ".join(causes)

    return ShortfallAnalysis(
        has_shortfall=has_shortfall,
        shortfall_type=stype,
        minimum_essential_cost_minor=est_cost,
        available_planning_minor=avail,
        estimated_shortfall_minor=shortfall_minor,
        estimated_shortfall_pkr=minor_to_pkr_str(shortfall_minor),
        hypothetical_reserve_release_available_minor=hyp_avail,
        shortfall_after_reserve_release_minor=shortfall_after_release,
        shortfall_after_reserve_release_pkr=minor_to_pkr_str(shortfall_after_release),
        is_exact_minimum=(essential_basket.solver_status == "OPTIMAL" and not has_missing and not has_unknown_cost),
        causes=causes,
        explanation=expl.strip(),
    )
