"""Deterministic BudgetOptimizer extending MartCompare with priority-aware affordability."""

from __future__ import annotations

import itertools
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from app.optimization.models import (
    BasketComparisonRequest,
    BasketComparisonResponse,
    BasketItemRequest,
    CandidateOffer,
    StrategyResult,
)
from app.optimization.rescue.models import (
    AffordabilityStatus,
    BudgetSnapshot,
    CashFlowProjection,
    CompletenessStatus,
    NetRequirementItem,
    RescueOptimizeRequest,
)
from app.services.martcompare_service import compare_baskets
from app.utils.finance import minor_to_pkr_str

MAX_OPTIONAL_EXACT_SUBSETS = 8  # 2^8 = 256 subsets for exact optional optimization


def _pick_best_strategy_for_budget(
    cmp_res: BasketComparisonResponse,
    max_budget_minor: int,
) -> tuple[str, StrategyResult]:
    """Select the best strategy: Balanced if affordable, else Multi-Store if affordable, else cheapest."""
    # Prefer balanced if complete & affordable
    if (
        cmp_res.balanced.coverage.is_complete_basket
        and cmp_res.balanced.estimated_total_minor is not None
        and cmp_res.balanced.estimated_total_minor <= max_budget_minor
    ):
        return "balanced", cmp_res.balanced

    # Else multi_store if complete & affordable
    if (
        cmp_res.multi_store.coverage.is_complete_basket
        and cmp_res.multi_store.estimated_total_minor is not None
        and cmp_res.multi_store.estimated_total_minor <= max_budget_minor
    ):
        return "multi_store", cmp_res.multi_store

    # Else single_store if complete & affordable
    if (
        cmp_res.single_store.coverage.is_complete_basket
        and cmp_res.single_store.estimated_total_minor is not None
        and cmp_res.single_store.estimated_total_minor <= max_budget_minor
    ):
        return "single_store", cmp_res.single_store

    # Otherwise return lowest-cost multi_store (so shortfall is computed against true minimum!)
    return "multi_store", cmp_res.multi_store


def _make_basket_req(
    req: RescueOptimizeRequest,
    items: list[BasketItemRequest],
    *,
    allow_brand_substitution: bool = False,
) -> BasketComparisonRequest:
    adjusted = (
        [it.model_copy(update={"allow_substitution": True}) for it in items]
        if allow_brand_substitution
        else items
    )
    return BasketComparisonRequest(
        city_id=req.city_id,
        items=adjusted,
        maximum_stores=req.maximum_stores,
        shopping_method=req.shopping_method,
        convenience_tolerance_minor=req.convenience_tolerance_minor,
        excluded_stores=req.excluded_stores,
        store_cost_assumptions=req.store_cost_assumptions,
        default_travel_cost_minor=req.default_travel_cost_minor,
        default_delivery_fee_minor=req.default_delivery_fee_minor,
        allow_unknown_stock=req.allow_unknown_stock,
        allow_conditional_offers=req.allow_conditional_offers,
        max_data_age_days=req.max_data_age_days,
    )


def _to_item_req(item: NetRequirementItem, use_min: bool = False) -> BasketItemRequest:
    qty = item.net_min_quantity if use_min else item.net_target_quantity
    return BasketItemRequest(
        product_id=item.product_id,
        quantity=qty,
        unit=item.normalized_unit,
        preferred_brand=item.preferred_brand,
        allow_substitution=item.allow_substitution,
    )


def compute_cash_flow(
    budget: BudgetSnapshot,
    proposed_cost_minor: int | None,
) -> CashFlowProjection:
    proj_rem = (
        budget.remaining_budget_minor - proposed_cost_minor
        if proposed_cost_minor is not None
        else None
    )
    proj_unalloc = (
        proj_rem - budget.protected_reserve_minor
        if proj_rem is not None
        else None
    )
    return CashFlowProjection(
        actual_remaining_budget_minor=budget.remaining_budget_minor,
        actual_remaining_budget_pkr=budget.remaining_budget_pkr,
        protected_reserve_minor=budget.protected_reserve_minor,
        protected_reserve_pkr=budget.protected_reserve_pkr,
        available_planning_budget_minor=budget.available_planning_minor,
        available_planning_budget_pkr=budget.available_planning_pkr,
        proposed_shopping_cost_minor=proposed_cost_minor,
        proposed_shopping_cost_pkr=minor_to_pkr_str(proposed_cost_minor) if proposed_cost_minor is not None else None,
        projected_remaining_budget_minor=proj_rem,
        projected_remaining_budget_pkr=minor_to_pkr_str(proj_rem) if proj_rem is not None else None,
        projected_unallocated_balance_minor=proj_unalloc,
        projected_unallocated_balance_pkr=minor_to_pkr_str(proj_unalloc) if proj_unalloc is not None else None,
    )


def optimize_rescue_budget(
    request: RescueOptimizeRequest,
    *,
    budget_snapshot: BudgetSnapshot,
    net_requirements: list[NetRequirementItem],
    db: Session | None = None,
    household_id: str | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    reference_date: date | None = None,
) -> dict:
    """Priority-ordered budget optimizer reusing MartCompare DP + store-subset enumeration."""
    max_spend = budget_snapshot.max_affordable_new_spending_minor

    essentials_all = [r for r in net_requirements if r.priority == "ESSENTIAL"]
    essentials_net_min = [r for r in essentials_all if r.net_min_quantity > 0]
    essentials_net_target = [r for r in essentials_all if r.net_target_quantity > 0]
    non_essentials = [
        r for r in net_requirements if r.priority in {"IMPORTANT", "OPTIONAL"} and r.net_target_quantity > 0
    ]

    # Case 0: Everything already covered by pantry!
    if not essentials_net_target and not non_essentials:
        return {
            "selected_strategy": "single_store",
            "recommended_basket": None,
            "essential_min_basket": None,
            "full_target_cmp": None,
            "affordability_status": "AFFORDABLE" if budget_snapshot.available_planning_minor >= 0 else "UNAFFORDABLE",
            "completeness_status": "COMPLETE_TARGETS",
            "solver_status": "OPTIMAL",
            "essential_coverage_pct": Decimal("100.00"),
            "target_coverage_pct": Decimal("100.00"),
            "deferred_products": [],
            "pbs_reference_basket": None,
            "price_observation_ids": [],
        }

    # Step 1: Evaluate Essential Minimums (to detect shortfall accurately)
    essential_min_cmp: BasketComparisonResponse | None = None
    essential_min_strat: StrategyResult | None = None
    if essentials_net_min:
        emin_req = _make_basket_req(request, [_to_item_req(r, use_min=True) for r in essentials_net_min])
        essential_min_cmp = compare_baskets(
            emin_req,
            db=db,
            household_id=household_id,
            candidate_offers=candidate_offers,
            reference_date=reference_date,
        )
        _, essential_min_strat = _pick_best_strategy_for_budget(essential_min_cmp, max_spend)

    # Check if essential minimums are feasible and affordable
    essentials_complete = (
        essential_min_strat is None or essential_min_strat.coverage.is_complete_basket
    )
    essentials_cost_known = (
        essential_min_strat is None or essential_min_strat.estimated_total_minor is not None
    )
    essentials_affordable = (
        essential_min_strat is None
        or (
            essential_min_strat.estimated_total_minor is not None
            and essential_min_strat.estimated_total_minor <= max_spend
        )
    )

    # Step 2: Evaluate Full Target Basket (for comparison & scenarios)
    all_target_reqs = [r for r in net_requirements if r.net_target_quantity > 0]
    full_target_cmp: BasketComparisonResponse | None = None
    if all_target_reqs:
        ft_req = _make_basket_req(request, [_to_item_req(r, use_min=False) for r in all_target_reqs])
        full_target_cmp = compare_baskets(
            ft_req,
            db=db,
            household_id=household_id,
            candidate_offers=candidate_offers,
            reference_date=reference_date,
        )

    # Branch A: Full target basket is complete, known-cost, and affordable!
    if full_target_cmp is not None:
        ft_name, ft_strat = _pick_best_strategy_for_budget(full_target_cmp, max_spend)
        if (
            ft_strat.coverage.is_complete_basket
            and ft_strat.estimated_total_minor is not None
            and ft_strat.estimated_total_minor <= max_spend
        ):
            aff: AffordabilityStatus = (
                "CONDITIONAL" if ft_strat.conditional_offer_count > 0 else "AFFORDABLE"
            )
            return {
                "selected_strategy": ft_name,
                "recommended_basket": ft_strat,
                "essential_min_basket": essential_min_strat,
                "full_target_cmp": full_target_cmp,
                "affordability_status": aff,
                "completeness_status": "COMPLETE_TARGETS",
                "solver_status": ft_strat.solver_status,
                "essential_coverage_pct": Decimal("100.00"),
                "target_coverage_pct": Decimal("100.00"),
                "deferred_products": [],
                "pbs_reference_basket": full_target_cmp.pbs_reference_basket,
                "price_observation_ids": full_target_cmp.price_observation_ids,
            }

    # Branch B: Essential minimums fit within budget -> keep essentials intact, optimize important/optional items!
    if essentials_complete and essentials_cost_known and essentials_affordable:
        # First see if Essential Targets (upgrading min -> target) fit
        chosen_essentials = essentials_net_min
        if essentials_net_target:
            et_req = _make_basket_req(request, [_to_item_req(r, use_min=False) for r in essentials_net_target])
            et_cmp = compare_baskets(
                et_req, db=db, household_id=household_id, candidate_offers=candidate_offers, reference_date=reference_date
            )
            et_name, et_strat = _pick_best_strategy_for_budget(et_cmp, max_spend)
            if (
                et_strat.coverage.is_complete_basket
                and et_strat.estimated_total_minor is not None
                and et_strat.estimated_total_minor <= max_spend
            ):
                chosen_essentials = essentials_net_target
                best_cmp = et_cmp
                best_name, best_strat = et_name, et_strat
            else:
                best_cmp = essential_min_cmp
                best_name, best_strat = _pick_best_strategy_for_budget(essential_min_cmp, max_spend) if essential_min_cmp else ("single_store", None)
        else:
            best_cmp = essential_min_cmp
            best_name, best_strat = ("single_store", None)

        # Optimize inclusion of IMPORTANT then OPTIONAL items without ever reducing essentials
        included_non_ess: list[NetRequirementItem] = []
        deferred_non_ess: list[NetRequirementItem] = list(non_essentials)

        if non_essentials:
            base_items = [_to_item_req(r, use_min=(chosen_essentials is essentials_net_min)) for r in chosen_essentials]
            if len(non_essentials) <= MAX_OPTIONAL_EXACT_SUBSETS:
                # Exact subset search maximizing (important_count, optional_count, -total_cost) within max_spend
                best_score = (0, 0, -(best_strat.estimated_total_minor or 0) if best_strat else 0)
                for r_len in range(1, len(non_essentials) + 1):
                    for sub in itertools.combinations(non_essentials, r_len):
                        cand_items = base_items + [_to_item_req(x, use_min=False) for x in sub]
                        c_cmp = compare_baskets(
                            _make_basket_req(request, cand_items),
                            db=db,
                            household_id=household_id,
                            candidate_offers=candidate_offers,
                            reference_date=reference_date,
                        )
                        c_name, c_strat = _pick_best_strategy_for_budget(c_cmp, max_spend)
                        if (
                            c_strat.coverage.is_complete_basket
                            and c_strat.estimated_total_minor is not None
                            and c_strat.estimated_total_minor <= max_spend
                        ):
                            imp_cnt = sum(1 for x in sub if x.priority == "IMPORTANT")
                            opt_cnt = sum(1 for x in sub if x.priority == "OPTIONAL")
                            score = (imp_cnt, opt_cnt, -c_strat.estimated_total_minor)
                            if score > best_score:
                                best_score = score
                                best_cmp = c_cmp
                                best_name, best_strat = c_name, c_strat
                                included_non_ess = list(sub)
                                inc_ids = {x.product_id for x in sub}
                                deferred_non_ess = [x for x in non_essentials if x.product_id not in inc_ids]
            else:
                # Priority-ordered greedy fallback for >8 optional items
                acc = list(base_items)
                deferred_non_ess = []
                for opt in non_essentials:
                    trial = acc + [_to_item_req(opt, use_min=False)]
                    c_cmp = compare_baskets(
                        _make_basket_req(request, trial),
                        db=db,
                        household_id=household_id,
                        candidate_offers=candidate_offers,
                        reference_date=reference_date,
                    )
                    c_name, c_strat = _pick_best_strategy_for_budget(c_cmp, max_spend)
                    if (
                        c_strat.coverage.is_complete_basket
                        and c_strat.estimated_total_minor is not None
                        and c_strat.estimated_total_minor <= max_spend
                    ):
                        acc = trial
                        best_cmp = c_cmp
                        best_name, best_strat = c_name, c_strat
                        included_non_ess.append(opt)
                    else:
                        deferred_non_ess.append(opt)

        total_reqs = len(net_requirements)
        fulfilled_targets = (
            len(essentials_all) - len(essentials_net_min)  # pantry-covered essentials
            + len(chosen_essentials)
            + len(included_non_ess)
        )
        target_pct = (
            (Decimal(min(fulfilled_targets, total_reqs)) * Decimal("100")) / Decimal(total_reqs)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        comp_status: CompletenessStatus = (
            "COMPLETE_TARGETS" if not deferred_non_ess and chosen_essentials is essentials_net_target else "COMPLETE_ESSENTIAL_MINIMUMS"
        )
        aff_status: AffordabilityStatus = (
            "CONDITIONAL" if (best_strat and best_strat.conditional_offer_count > 0) else "AFFORDABLE"
        )
        return {
            "selected_strategy": best_name,
            "recommended_basket": best_strat,
            "essential_min_basket": essential_min_strat,
            "full_target_cmp": full_target_cmp,
            "affordability_status": aff_status,
            "completeness_status": comp_status,
            "solver_status": best_strat.solver_status if best_strat else "OPTIMAL",
            "essential_coverage_pct": Decimal("100.00"),
            "target_coverage_pct": target_pct,
            "deferred_products": [d.product_id for d in deferred_non_ess],
            "pbs_reference_basket": full_target_cmp.pbs_reference_basket if full_target_cmp else (best_cmp.pbs_reference_basket if best_cmp else None),
            "price_observation_ids": best_cmp.price_observation_ids if best_cmp else [],
        }

    # Branch C: Essential minimums have a budget shortfall, missing offers, or unknown costs
    if not essentials_complete:
        comp_status = "INSUFFICIENT_DATA" if (essential_min_strat and essential_min_strat.coverage.fulfilled_line_count == 0) else "PARTIAL_ESSENTIALS"
        aff_status = (
            "UNAFFORDABLE"
            if (essential_min_strat and essential_min_strat.product_subtotal_minor > max_spend)
            else "UNKNOWN"
        )
    elif not essentials_cost_known:
        comp_status = "COMPLETE_ESSENTIAL_MINIMUMS"
        aff_status = "CONDITIONAL" if (essential_min_strat and essential_min_strat.product_subtotal_minor <= max_spend) else "UNKNOWN"
    else:
        comp_status = "PARTIAL_ESSENTIALS"
        aff_status = "UNAFFORDABLE"

    ess_total = len(essentials_all) or 1
    pantry_ess = len(essentials_all) - len(essentials_net_min)
    fulfilled_ess = pantry_ess + (essential_min_strat.coverage.fulfilled_line_count if essential_min_strat else 0)
    ess_pct = (
        (Decimal(fulfilled_ess) * Decimal("100")) / Decimal(ess_total)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "selected_strategy": "multi_store",
        "recommended_basket": essential_min_strat,
        "essential_min_basket": essential_min_strat,
        "full_target_cmp": full_target_cmp,
        "affordability_status": aff_status,
        "completeness_status": comp_status,
        "solver_status": essential_min_strat.solver_status if essential_min_strat else "INFEASIBLE",
        "essential_coverage_pct": ess_pct,
        "target_coverage_pct": ess_pct,
        "deferred_products": [r.product_id for r in non_essentials],
        "pbs_reference_basket": full_target_cmp.pbs_reference_basket if full_target_cmp else (essential_min_cmp.pbs_reference_basket if essential_min_cmp else None),
        "price_observation_ids": essential_min_cmp.price_observation_ids if essential_min_cmp else [],
    }
