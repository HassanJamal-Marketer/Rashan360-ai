"""Store-grouped ShoppingListService (copyable text + structured store allocations; never places orders)."""

from __future__ import annotations

from app.models.base import utcnow
from app.optimization.models import (
    BasketComparisonResponse,
    ShoppingListOut,
    ShoppingListStoreGroup,
    StrategyResult,
)
from app.utils.finance import minor_to_pkr_str


def generate_shopping_list(
    comparison: BasketComparisonResponse,
    strategy: str = "balanced",
) -> ShoppingListOut:
    """Agent-callable deterministic store-grouped shopping list generator."""
    strat_map: dict[str, StrategyResult] = {
        "single_store": comparison.single_store,
        "multi_store": comparison.multi_store,
        "balanced": comparison.balanced,
    }
    chosen = strat_map.get(strategy)
    if chosen is None:
        raise ValueError(f"Unknown strategy '{strategy}'. Choose single_store, multi_store, or balanced.")

    groups: list[ShoppingListStoreGroup] = []
    lines: list[str] = [
        f"Rashan360 AI — Shopping List ({strategy.replace('_', ' ').title()})",
        f"City: {comparison.city_id} | Comparison ID: {comparison.comparison_id}",
        "Note: Estimated prices based on recorded observations (not an automated order).",
        "",
    ]

    for st in chosen.stores:
        scopes = sorted({a.location_scope for a in st.allocations})
        loc_note = ", ".join(scopes) if scopes else "Verified city scope"
        groups.append(
            ShoppingListStoreGroup(
                store_key=st.store_key,
                store_name=st.store_name,
                retailer_name=st.retailer_name,
                location_note=loc_note,
                items=list(st.allocations),
                product_subtotal_minor=st.product_subtotal_minor,
                additional_costs_minor=st.additional_costs_minor,
                estimated_store_total_minor=st.estimated_store_total_minor,
                unknown_cost_fields=list(st.unknown_cost_fields),
            )
        )
        lines.append(f"=== {st.store_name} ({loc_note}) ===")
        for item in st.allocations:
            brand_part = f" [{item.brand_name}]" if item.brand_name else ""
            lines.append(
                f"  - {item.package_count} x {item.original_product_name}{brand_part} "
                f"({item.package_quantity} {item.package_unit}) = PKR {minor_to_pkr_str(item.total_cost_minor)} "
                f"[Obs: {item.observation_date.isoformat()}]"
            )
        lines.append(f"  Store Grocery Subtotal: PKR {minor_to_pkr_str(st.product_subtotal_minor)}")
        if st.additional_costs_minor is not None:
            lines.append(f"  Store Additional Costs: PKR {minor_to_pkr_str(st.additional_costs_minor)}")
            lines.append(f"  Store Estimated Total:  PKR {minor_to_pkr_str(st.estimated_store_total_minor or 0)}")
        else:
            lines.append(f"  Store Additional Costs: Unknown ({', '.join(st.unknown_cost_fields)})")
        lines.append("")

    if chosen.missing_products:
        lines.append("=== Missing / Unavailable Items ===")
        for mp in chosen.missing_products:
            lines.append(f"  - {mp.product_id} ({mp.required_quantity} {mp.required_unit}): {mp.reason}")
        lines.append("")

    lines.append(f"Total Grocery Subtotal: PKR {minor_to_pkr_str(chosen.product_subtotal_minor)}")
    if chosen.estimated_total_minor is not None:
        lines.append(f"Estimated Final Total:  PKR {minor_to_pkr_str(chosen.estimated_total_minor)}")
    else:
        lines.append("Estimated Final Total:  Unknown (additional costs incomplete)")

    return ShoppingListOut(
        comparison_id=comparison.comparison_id,
        strategy=strategy,
        city_id=comparison.city_id,
        generated_at=utcnow(),
        store_groups=groups,
        product_subtotal_minor=chosen.product_subtotal_minor,
        additional_costs_minor=chosen.additional_costs_minor,
        estimated_total_minor=chosen.estimated_total_minor,
        missing_products=list(chosen.missing_products),
        warnings=list(chosen.warnings),
        copyable_text="\n".join(lines),
    )
