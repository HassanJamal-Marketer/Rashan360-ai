"""Deterministic MultiStoreOptimizer using exact bounded store-subset enumeration."""

from __future__ import annotations

import itertools
import time
from decimal import Decimal, ROUND_HALF_UP

from app.optimization.cost_calculator import ShoppingCostCalculator
from app.optimization.models import (
    MAX_CANDIDATE_STORES,
    MAX_STORE_SUBSETS,
    BasketComparisonRequest,
    CandidateOffer,
    CostCompleteness,
    CoverageMetrics,
    MissingProductInfo,
    PackageAllocation,
    SolverStatus,
    StoreCostAssumption,
    StoreCostBreakdown,
    StrategyResult,
)
from app.optimization.package_calculator import PackageCalculator
from app.utils.finance import minor_to_pkr_str


def _coverage(requested: int, fulfilled: int) -> CoverageMetrics:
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


class MultiStoreOptimizer:
    """Exact bounded store-subset enumeration minimizing total grocery + store activation costs."""

    def __init__(self) -> None:
        self.pkg_calc = PackageCalculator()
        self.cost_calc = ShoppingCostCalculator()

    def optimize(
        self,
        request: BasketComparisonRequest,
        normalized_items: list[tuple[str, Decimal, Decimal, str, str]],
        eligible_by_product: dict[str, list[tuple[CandidateOffer, bool]]],
        assumptions_by_store: dict[str, StoreCostAssumption],
    ) -> tuple[StrategyResult, list[StrategyResult]]:
        start_time = time.monotonic()

        # Gather all stores present across eligible offers
        store_meta: dict[str, tuple[str, str, int | None, int | None, int | None]] = {}
        store_item_count: dict[str, int] = {}
        for pid, offers in eligible_by_product.items():
            seen_for_pid: set[str] = set()
            for off, _ in offers:
                if off.store_key not in store_meta:
                    store_meta[off.store_key] = (
                        off.store_name,
                        off.retailer_name,
                        off.store_delivery_fee_minor,
                        off.store_minimum_order_minor,
                        off.store_free_delivery_threshold_minor,
                    )
                if off.store_key not in seen_for_pid:
                    store_item_count[off.store_key] = store_item_count.get(off.store_key, 0) + 1
                    seen_for_pid.add(off.store_key)

        if not store_meta:
            res = StrategyResult(
                strategy="multi_store",
                solver_status="INSUFFICIENT_DATA",
                cost_completeness="INCOMPLETE_BASKET",
                coverage=_coverage(len(normalized_items), 0),
                store_count=0,
                missing_products=[
                    MissingProductInfo(
                        product_id=pid,
                        required_quantity=orig_q,
                        required_unit=orig_u,
                        reason="No eligible offers found.",
                        reason_codes=["NO_ELIGIBLE_OFFERS"],
                    )
                    for pid, orig_q, _, orig_u, _ in normalized_items
                ],
                explanation="Insufficient eligible offers to build a multi-store basket.",
            )
            return res, []

        pruned = False
        timed_out = False
        candidate_store_keys = sorted(
            store_meta.keys(),
            key=lambda k: (-store_item_count.get(k, 0), k),
        )
        if len(candidate_store_keys) > MAX_CANDIDATE_STORES:
            candidate_store_keys = candidate_store_keys[:MAX_CANDIDATE_STORES]
            pruned = True

        max_k = min(request.maximum_stores, len(candidate_store_keys))
        all_evaluated: list[StrategyResult] = []
        subsets_evaluated = 0

        for k in range(1, max_k + 1):
            for subset in itertools.combinations(candidate_store_keys, k):
                if (time.monotonic() - start_time) > request.solver_timeout_seconds:
                    timed_out = True
                    break
                if subsets_evaluated >= MAX_STORE_SUBSETS:
                    pruned = True
                    break
                subsets_evaluated += 1

                subset_set = set(subset)
                allocs_by_store: dict[str, list[PackageAllocation]] = {s: [] for s in subset}
                missing: list[MissingProductInfo] = []
                excess_by_dim: dict[str, Decimal] = {}
                conditional_count = 0
                pkg_pruned = False

                for pid, orig_q, norm_q, orig_u, norm_u in normalized_items:
                    pool = [
                        (off, is_cond)
                        for off, is_cond in eligible_by_product.get(pid, [])
                        if off.store_key in subset_set
                    ]
                    if not pool:
                        missing.append(
                            MissingProductInfo(
                                product_id=pid,
                                required_quantity=orig_q,
                                required_unit=orig_u,
                                reason="No eligible offer available in selected store subset.",
                                reason_codes=["NOT_AVAILABLE_IN_SUBSET"],
                            )
                        )
                        continue

                    plan = self.pkg_calc.optimize_mixed_packages(pool, norm_q, orig_q, orig_u)
                    if plan.solver_status != "OPTIMAL":
                        pkg_pruned = True
                    for a in plan.allocations:
                        allocs_by_store[a.store_key].append(a)
                        if a.is_conditional:
                            conditional_count += 1
                    excess_by_dim[norm_u] = excess_by_dim.get(norm_u, Decimal("0")) + plan.excess_quantity

                # Only activate stores that actually received at least one allocation
                active_stores = [s for s in subset if allocs_by_store[s]]
                if len(active_stores) != len(subset):
                    # Subsets with unused stores are already evaluated at smaller k
                    continue

                breakdowns: list[StoreCostBreakdown] = []
                all_unknown_fields: list[str] = []
                min_order_ok = True
                warnings: list[str] = []
                subtotal_all = 0
                additional_all: int | None = 0

                for skey in active_stores:
                    sname, rname, s_del, s_min, s_free = store_meta[skey]
                    bd = self.cost_calc.calculate_store_costs(
                        store_key=skey,
                        store_name=sname,
                        retailer_name=rname,
                        allocations=allocs_by_store[skey],
                        shopping_method=request.shopping_method,
                        assumption=assumptions_by_store.get(skey),
                        store_delivery_fee_minor=s_del,
                        store_minimum_order_minor=s_min,
                        store_free_delivery_threshold_minor=s_free,
                        default_travel_cost_minor=request.default_travel_cost_minor,
                        default_delivery_fee_minor=request.default_delivery_fee_minor,
                    )
                    breakdowns.append(bd)
                    subtotal_all += bd.product_subtotal_minor
                    if not bd.minimum_order_met:
                        min_order_ok = False
                        warnings.append(
                            f"Minimum order PKR {minor_to_pkr_str(bd.minimum_order_minor or 0)} not met at {sname}."
                        )
                    if bd.unknown_cost_fields:
                        additional_all = None
                        for uf in bd.unknown_cost_fields:
                            all_unknown_fields.append(f"{sname}:{uf}")
                    elif additional_all is not None and bd.additional_costs_minor is not None:
                        additional_all += bd.additional_costs_minor

                est_total = (
                    subtotal_all + additional_all if additional_all is not None else None
                )
                cov = _coverage(len(normalized_items), len(normalized_items) - len(missing))

                if not cov.is_complete_basket:
                    cost_comp: CostCompleteness = "INCOMPLETE_BASKET"
                elif all_unknown_fields:
                    cost_comp = "KNOWN_SUBTOTAL_ONLY"
                    warnings.append(
                        f"Unknown additional costs ({', '.join(all_unknown_fields)}); final total cannot be confirmed."
                    )
                elif conditional_count > 0:
                    cost_comp = "CONDITIONAL_ESTIMATED_COST"
                else:
                    cost_comp = "COMPLETE_ESTIMATED_COST"

                status: SolverStatus = (
                    "INFEASIBLE"
                    if (not cov.is_complete_basket or not min_order_ok)
                    else "FEASIBLE_NOT_PROVEN_OPTIMAL"
                    if (pruned or pkg_pruned or timed_out)
                    else "OPTIMAL"
                )

                store_names = ", ".join(b.store_name for b in breakdowns)
                if cov.is_complete_basket and est_total is not None:
                    expl = (
                        f"Uses {len(breakdowns)} store(s) ({store_names}) for an estimated total of "
                        f"PKR {minor_to_pkr_str(est_total)} "
                        f"(groceries PKR {minor_to_pkr_str(subtotal_all)} + "
                        f"additional costs PKR {minor_to_pkr_str(additional_all or 0)})."
                    )
                elif cov.is_complete_basket:
                    expl = (
                        f"Uses {len(breakdowns)} store(s) ({store_names}) with grocery subtotal "
                        f"PKR {minor_to_pkr_str(subtotal_all)}, but final total is unknown due to missing cost fields."
                    )
                else:
                    expl = (
                        f"Incomplete basket across {store_names}: {cov.fulfilled_line_count}/{cov.requested_line_count} "
                        f"items fulfilled ({cov.line_coverage_percentage}% coverage)."
                    )

                all_evaluated.append(
                    StrategyResult(
                        strategy="multi_store",
                        solver_status=status,
                        cost_completeness=cost_comp,
                        coverage=cov,
                        store_count=len(breakdowns),
                        stores=breakdowns,
                        product_subtotal_minor=subtotal_all,
                        additional_costs_minor=additional_all,
                        estimated_total_minor=est_total,
                        total_excess_units_by_dim={
                            d: str(q.normalize()) for d, q in excess_by_dim.items() if q > 0
                        },
                        missing_products=missing,
                        conditional_offer_count=conditional_count,
                        unknown_cost_fields=all_unknown_fields,
                        warnings=warnings,
                        explanation=expl,
                    )
                )
            if timed_out or pruned:
                break

        if not all_evaluated:
            return (
                StrategyResult(
                    strategy="multi_store",
                    solver_status="TIME_LIMIT_REACHED" if timed_out else "INFEASIBLE",
                    cost_completeness="INCOMPLETE_BASKET",
                    coverage=_coverage(len(normalized_items), 0),
                    store_count=0,
                    explanation="No feasible multi-store basket found within solver limits.",
                ),
                [],
            )

        def _rank(r: StrategyResult) -> tuple:
            min_ok = all(s.minimum_order_met for s in r.stores)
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
                r.store_count,
            )

        all_evaluated.sort(key=_rank)
        best = all_evaluated[0]
        if timed_out and best.solver_status == "OPTIMAL":
            best.solver_status = "TIME_LIMIT_REACHED"
        elif pruned and best.solver_status == "OPTIMAL":
            best.solver_status = "FEASIBLE_NOT_PROVEN_OPTIMAL"
        return best, all_evaluated
