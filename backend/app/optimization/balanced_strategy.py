"""Deterministic BalancedBasketOptimizer using transparent convenience-tolerance rules."""

from __future__ import annotations

from decimal import Decimal

from app.optimization.models import StrategyResult
from app.utils.finance import minor_to_pkr_str


def _total_excess_score(r: StrategyResult) -> Decimal:
    return sum((Decimal(v) for v in r.total_excess_units_by_dim.values()), Decimal("0"))


class BalancedBasketOptimizer:
    """Balances total estimated cost and store count using an explicit convenience tolerance."""

    def select_balanced(
        self,
        *,
        all_candidates: list[StrategyResult],
        best_multi: StrategyResult,
        convenience_tolerance_minor: int,
    ) -> StrategyResult:
        # Collect all complete, minimum-order-met, known-cost candidates
        eligible = [
            c
            for c in all_candidates
            if c.coverage.is_complete_basket
            and c.estimated_total_minor is not None
            and all(s.minimum_order_met for s in c.stores)
        ]

        if not eligible:
            fallback = best_multi.model_copy(deep=True)
            fallback.strategy = "balanced"
            fallback.explanation = (
                "No complete, fully costed basket available for convenience-tolerance balancing; "
                + fallback.explanation
            )
            return fallback

        lowest_cost = min(c.estimated_total_minor for c in eligible if c.estimated_total_minor is not None)
        within_tolerance = [
            c
            for c in eligible
            if c.estimated_total_minor is not None
            and c.estimated_total_minor <= lowest_cost + convenience_tolerance_minor
        ]

        # Transparent deterministic rule:
        # 1. Fewest stores within convenience tolerance
        # 2. Lowest estimated total cost
        # 3. Lowest excess quantity
        within_tolerance.sort(
            key=lambda c: (
                c.store_count,
                c.estimated_total_minor if c.estimated_total_minor is not None else 10**18,
                _total_excess_score(c),
            )
        )

        chosen = within_tolerance[0].model_copy(deep=True)
        chosen.strategy = "balanced"
        extra_minor = (chosen.estimated_total_minor or 0) - lowest_cost
        store_names = ", ".join(s.store_name for s in chosen.stores)

        if extra_minor == 0:
            chosen.explanation = (
                f"Balanced recommendation matches the lowest-cost basket ({store_names}, "
                f"{chosen.store_count} store(s)) at PKR {minor_to_pkr_str(chosen.estimated_total_minor or 0)}."
            )
        else:
            chosen.explanation = (
                f"Balanced recommendation selects {chosen.store_count} store(s) ({store_names}) at "
                f"PKR {minor_to_pkr_str(chosen.estimated_total_minor or 0)}, paying PKR {minor_to_pkr_str(extra_minor)} "
                f"more than the lowest multi-store option (within your PKR {minor_to_pkr_str(convenience_tolerance_minor)} "
                f"convenience tolerance) to visit fewer stores."
            )
        return chosen
