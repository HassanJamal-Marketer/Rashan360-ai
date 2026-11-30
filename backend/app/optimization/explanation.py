"""Deterministic structured explanation generator for MartCompare results."""

from __future__ import annotations

from app.optimization.models import BasketComparisonResponse
from app.utils.finance import minor_to_pkr_str


def build_comparison_explanation(result: BasketComparisonResponse) -> dict:
    """Return a deterministic, structured explanation derived strictly from calculated results."""
    highlights: list[str] = []

    if result.single_store.coverage.is_complete_basket and result.single_store.estimated_total_minor is not None:
        highlights.append(
            f"Best single-store option: {result.single_store.stores[0].store_name} "
            f"at PKR {minor_to_pkr_str(result.single_store.estimated_total_minor)}."
        )
    else:
        highlights.append(
            f"No complete single-store basket available ({result.single_store.coverage.line_coverage_percentage}% max coverage)."
        )

    if result.multi_store.coverage.is_complete_basket and result.multi_store.estimated_total_minor is not None:
        highlights.append(result.multi_store.explanation)
        if result.multi_store.savings_vs_baseline and result.multi_store.savings_vs_baseline.estimated_savings_minor > 0:
            highlights.append(result.multi_store.savings_vs_baseline.note)
    elif result.multi_store.unknown_cost_fields:
        highlights.append(
            f"Complete multi-store total is unknown due to missing cost fields: {', '.join(result.multi_store.unknown_cost_fields)}."
        )

    highlights.append(result.balanced.explanation)

    if result.pbs_reference_basket and result.pbs_reference_basket.estimated_reference_total_minor is not None:
        highlights.append(
            f"Estimated PBS benchmark basket ({result.pbs_reference_basket.covered_line_count}/"
            f"{result.pbs_reference_basket.requested_line_count} items): "
            f"PKR {minor_to_pkr_str(result.pbs_reference_basket.estimated_reference_total_minor)} "
            f"(statistical survey reference only, not a purchasable store)."
        )

    return {
        "comparison_id": result.comparison_id,
        "city_id": result.city_id,
        "recommended_strategy": result.recommended_strategy,
        "single_store_explanation": result.single_store.explanation,
        "multi_store_explanation": result.multi_store.explanation,
        "balanced_explanation": result.balanced.explanation,
        "highlights": highlights,
        "excluded_offer_summary": result.excluded_offer_summary,
    }
