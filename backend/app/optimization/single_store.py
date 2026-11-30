"""Deterministic SingleStoreOptimizer."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from app.optimization.cost_calculator import ShoppingCostCalculator
from app.optimization.models import (
    BasketComparisonRequest,
    CandidateOffer,
    CostCompleteness,
    CoverageMetrics,
    MissingProductInfo,
    PackageAllocation,
    SolverStatus,
    StoreCostAssumption,
    StrategyResult,
)
from app.optimization.package_calculator import PackageCalculator
from app.utils.finance import minor_to_pkr_str


def _compute_coverage(requested: int, fulfilled: int) -> CoverageMetrics:
    missing = max(0, requested - fulfilled)
    pct = (
        (Decimal(fulfilled) * Decimal("100")) / Decimal(requested)
        if requested > 0
        else Decimal("0")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return CoverageMetrics(
        requested_line_count=requested,
        fulfilled_line_count=fulfilled,
        partially_fulfilled_line_count=0,
        missing_line_count=missing,
        line_coverage_percentage=pct,
        is_complete_basket=(missing == 0 and requested > 0),
    )


def _summarize_excess(excess_by_dim: dict[str, Decimal]) -> dict[str, str]:
    return {dim: str(qty.normalize()) for dim, qty in excess_by_dim.items() if qty > 0}


class SingleStoreOptimizer:
    """Finds the lowest estimated complete basket from a single eligible store or shop."""

    def __init__(self) -> None:
        self.pkg_calc = PackageCalculator()
        self.cost_calc = ShoppingCostCalculator()

    def optimize(
        self,
        request: BasketComparisonRequest,
        normalized_items: list[tuple[str, Decimal, Decimal, str, str]],
        # (product_id, orig_qty, norm_qty, orig_unit, norm_unit)
        eligible_by_product: dict[str, list[tuple[CandidateOffer, bool]]],
        assumptions_by_store: dict[str, StoreCostAssumption],
    ) -> tuple[StrategyResult, list[StrategyResult]]:
        # Discover all candidate stores present across eligible offers
        store_meta: dict[str, tuple[str, str, int | None, int | None, int | None]] = {}
        for offers in eligible_by_product.values():
            for off, _ in offers:
                if off.store_key not in store_meta:
                    store_meta[off.store_key] = (
                        off.store_name,
                        off.retailer_name,
                        off.store_delivery_fee_minor,
                        off.store_minimum_order_minor,
                        off.store_free_delivery_threshold_minor,
                    )

        if not store_meta:
            empty_cov = _compute_coverage(len(normalized_items), 0)
            missing = [
                MissingProductInfo(
                    product_id=pid,
                    required_quantity=orig_q,
                    required_unit=orig_u,
                    reason="No eligible retailer or confirmed quotation offers found for this city.",
                    reason_codes=["NO_ELIGIBLE_OFFERS"],
                )
                for pid, orig_q, _, orig_u, _ in normalized_items
            ]
            res = StrategyResult(
                strategy="single_store",
                solver_status="INSUFFICIENT_DATA",
                cost_completeness="INCOMPLETE_BASKET",
                coverage=empty_cov,
                store_count=0,
                missing_products=missing,
                warnings=["NO_COMPLETE_SINGLE_STORE_BASKET"],
                explanation="No eligible store or confirmed private quotation has offers for the requested items.",
            )
            return res, []

        candidates: list[StrategyResult] = []
        for skey, (sname, rname, s_del, s_min, s_free) in store_meta.items():
            allocs: list[PackageAllocation] = []
            missing: list[MissingProductInfo] = []
            excess_by_dim: dict[str, Decimal] = {}
            conditional_count = 0
            solver_status: SolverStatus = "OPTIMAL"

            for pid, orig_q, norm_q, orig_u, norm_u in normalized_items:
                store_offers = [
                    (off, is_cond)
                    for off, is_cond in eligible_by_product.get(pid, [])
                    if off.store_key == skey
                ]
                if not store_offers:
                    missing.append(
                        MissingProductInfo(
                            product_id=pid,
                            required_quantity=orig_q,
                            required_unit=orig_u,
                            reason=f"Not available in eligible offers at {sname}.",
                            reason_codes=["NOT_AVAILABLE_AT_STORE"],
                        )
                    )
                    continue

                plan = self.pkg_calc.optimize_mixed_packages(
                    store_offers, norm_q, orig_q, orig_u
                )
                if plan.solver_status != "OPTIMAL":
                    solver_status = plan.solver_status
                allocs.extend(plan.allocations)
                for a in plan.allocations:
                    if a.is_conditional:
                        conditional_count += 1
                excess_by_dim[norm_u] = excess_by_dim.get(norm_u, Decimal("0")) + plan.excess_quantity

            cov = _compute_coverage(len(normalized_items), len(normalized_items) - len(missing))
            breakdown = self.cost_calc.calculate_store_costs(
                store_key=skey,
                store_name=sname,
                retailer_name=rname,
                allocations=allocs,
                shopping_method=request.shopping_method,
                assumption=assumptions_by_store.get(skey),
                store_delivery_fee_minor=s_del,
                store_minimum_order_minor=s_min,
                store_free_delivery_threshold_minor=s_free,
                default_travel_cost_minor=request.default_travel_cost_minor,
                default_delivery_fee_minor=request.default_delivery_fee_minor,
            )

            warnings: list[str] = []
            if not breakdown.minimum_order_met:
                warnings.append(
                    f"Minimum order PKR {minor_to_pkr_str(breakdown.minimum_order_minor or 0)} not met at {sname}."
                )
            if breakdown.unknown_cost_fields:
                warnings.append(
                    f"Unknown additional costs ({', '.join(breakdown.unknown_cost_fields)}); final total cannot be confirmed."
                )

            if not cov.is_complete_basket:
                cost_comp: CostCompleteness = "INCOMPLETE_BASKET"
            elif breakdown.unknown_cost_fields:
                cost_comp = "KNOWN_SUBTOTAL_ONLY"
            elif conditional_count > 0:
                cost_comp = "CONDITIONAL_ESTIMATED_COST"
            else:
                cost_comp = "COMPLETE_ESTIMATED_COST"

            if cov.is_complete_basket and breakdown.estimated_store_total_minor is not None:
                expl = (
                    f"{sname} fulfills all {cov.requested_line_count} item(s) for an estimated total of "
                    f"PKR {minor_to_pkr_str(breakdown.estimated_store_total_minor)} "
                    f"(groceries PKR {minor_to_pkr_str(breakdown.product_subtotal_minor)} + "
                    f"additional costs PKR {minor_to_pkr_str(breakdown.additional_costs_minor or 0)})."
                )
            elif cov.is_complete_basket:
                expl = (
                    f"{sname} fulfills all {cov.requested_line_count} item(s) with grocery subtotal "
                    f"PKR {minor_to_pkr_str(breakdown.product_subtotal_minor)}, but final total is unknown "
                    f"due to missing {', '.join(breakdown.unknown_cost_fields)}."
                )
            else:
                expl = (
                    f"{sname} covers {cov.fulfilled_line_count}/{cov.requested_line_count} item(s) "
                    f"({cov.line_coverage_percentage}% coverage); {cov.missing_line_count} item(s) missing."
                )

            candidates.append(
                StrategyResult(
                    strategy="single_store",
                    solver_status=solver_status if (cov.is_complete_basket and breakdown.minimum_order_met) else "INFEASIBLE",
                    cost_completeness=cost_comp,
                    coverage=cov,
                    store_count=1 if allocs else 0,
                    stores=[breakdown] if allocs else [],
                    product_subtotal_minor=breakdown.product_subtotal_minor,
                    additional_costs_minor=breakdown.additional_costs_minor,
                    estimated_total_minor=breakdown.estimated_store_total_minor,
                    total_excess_units_by_dim=_summarize_excess(excess_by_dim),
                    missing_products=missing,
                    conditional_offer_count=conditional_count,
                    unknown_cost_fields=list(breakdown.unknown_cost_fields),
                    warnings=warnings,
                    explanation=expl,
                )
            )

        # Strict ranking:
        # 1. Complete basket + minimum order met
        # 2. Known total (never rank unknown-total ahead of known-total!)
        # 3. Unconditional before conditional
        # 4. Lowest estimated total (or lowest subtotal for partial/unknown)
        def _rank_key(r: StrategyResult) -> tuple:
            min_ok = all(s.minimum_order_met for s in r.stores) if r.stores else False
            is_comp = r.coverage.is_complete_basket and min_ok
            has_known = r.estimated_total_minor is not None
            is_uncond = r.conditional_offer_count == 0
            cost = r.estimated_total_minor if has_known else r.product_subtotal_minor
            return (
                0 if is_comp else 1,
                0 if has_known else 1,
                0 if is_uncond else 1,
                -r.coverage.fulfilled_line_count,
                cost,
            )

        candidates.sort(key=_rank_key)
        best = candidates[0]
        if not best.coverage.is_complete_basket:
            best.warnings = ["NO_COMPLETE_SINGLE_STORE_BASKET", *best.warnings]
        return best, candidates
