"""Deterministic SavingsCalculator with strict equivalence and cost-completeness guards."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from app.optimization.models import SavingsResult, StrategyResult
from app.utils.finance import minor_to_pkr_str


class SavingsCalculator:
    """Calculates estimated savings ONLY between comparable complete baskets with known totals."""

    def calculate(
        self,
        *,
        baseline: StrategyResult,
        alternative: StrategyResult,
        baseline_label: str = "Best single-store basket",
    ) -> SavingsResult | None:
        if not baseline.coverage.is_complete_basket or not alternative.coverage.is_complete_basket:
            return None
        if baseline.estimated_total_minor is None or alternative.estimated_total_minor is None:
            return None
        if baseline.cost_completeness == "KNOWN_SUBTOTAL_ONLY" or alternative.cost_completeness == "KNOWN_SUBTOTAL_ONLY":
            return None

        base_minor = baseline.estimated_total_minor
        alt_minor = alternative.estimated_total_minor
        diff_minor = base_minor - alt_minor

        pct: Decimal | None = None
        if base_minor > 0:
            pct = (
                (Decimal(diff_minor) * Decimal("100")) / Decimal(base_minor)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if diff_minor > 0:
            note = (
                f"Estimated savings of PKR {minor_to_pkr_str(diff_minor)}"
                + (f" ({pct}%)" if pct is not None else "")
                + f" compared to {baseline_label} (estimate only; does not modify household budget)."
            )
        elif diff_minor == 0:
            note = f"Identical estimated total to {baseline_label}."
        else:
            note = (
                f"Costs PKR {minor_to_pkr_str(abs(diff_minor))} more than {baseline_label} "
                f"(convenience/preference trade-off)."
            )

        return SavingsResult(
            baseline_label=baseline_label,
            baseline_total_minor=base_minor,
            alternative_total_minor=alt_minor,
            estimated_savings_minor=diff_minor,
            estimated_savings_pkr=minor_to_pkr_str(diff_minor),
            savings_percentage=pct,
            is_comparable=True,
            note=note,
        )
