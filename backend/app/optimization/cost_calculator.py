"""Deterministic ShoppingCostCalculator for IN_STORE, DELIVERY, and MIXED shopping methods."""

from __future__ import annotations

from app.optimization.models import (
    PackageAllocation,
    ShoppingMethod,
    StoreCostAssumption,
    StoreCostBreakdown,
)


class ShoppingCostCalculator:
    """Computes store-level additional costs without ever turning unknown fees into zero."""

    def calculate_store_costs(
        self,
        *,
        store_key: str,
        store_name: str,
        retailer_name: str,
        allocations: list[PackageAllocation],
        shopping_method: ShoppingMethod,
        assumption: StoreCostAssumption | None = None,
        store_delivery_fee_minor: int | None = None,
        store_minimum_order_minor: int | None = None,
        store_free_delivery_threshold_minor: int | None = None,
        default_travel_cost_minor: int | None = None,
        default_delivery_fee_minor: int | None = None,
    ) -> StoreCostBreakdown:
        subtotal = sum(a.total_cost_minor for a in allocations)
        unknown_fields: list[str] = []

        travel_cost: int | None = None
        delivery_fee: int | None = None
        free_delivery_applied = False

        min_order = (
            assumption.minimum_order_minor
            if assumption and assumption.minimum_order_minor is not None
            else store_minimum_order_minor
        )
        free_thresh = (
            assumption.free_delivery_threshold_minor
            if assumption and assumption.free_delivery_threshold_minor is not None
            else store_free_delivery_threshold_minor
        )
        min_order_met = True if min_order is None else (subtotal >= min_order)

        if shopping_method in {"IN_STORE", "MIXED"}:
            if assumption and assumption.travel_cost_minor is not None:
                travel_cost = assumption.travel_cost_minor
            elif default_travel_cost_minor is not None:
                travel_cost = default_travel_cost_minor
            elif shopping_method == "IN_STORE":
                unknown_fields.append("travel_cost")

        if shopping_method in {"DELIVERY", "MIXED"}:
            # Check verified free-delivery threshold first
            if free_thresh is not None and subtotal >= free_thresh:
                delivery_fee = 0
                free_delivery_applied = True
            elif assumption and assumption.delivery_fee_minor is not None:
                delivery_fee = assumption.delivery_fee_minor
            elif store_delivery_fee_minor is not None:
                delivery_fee = store_delivery_fee_minor
            elif default_delivery_fee_minor is not None:
                delivery_fee = default_delivery_fee_minor
            else:
                unknown_fields.append("delivery_fee")

        if unknown_fields:
            additional_total: int | None = None
            estimated_total: int | None = None
        else:
            additional_total = (travel_cost or 0) + (delivery_fee or 0)
            estimated_total = subtotal + additional_total

        return StoreCostBreakdown(
            store_key=store_key,
            store_name=store_name,
            retailer_name=retailer_name,
            product_subtotal_minor=subtotal,
            travel_cost_minor=travel_cost,
            delivery_fee_minor=delivery_fee,
            free_delivery_applied=free_delivery_applied,
            minimum_order_minor=min_order,
            minimum_order_met=min_order_met,
            additional_costs_minor=additional_total,
            unknown_cost_fields=unknown_fields,
            estimated_store_total_minor=estimated_total,
            allocations=allocations,
        )
