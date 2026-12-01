"""Alternative scenario generator (reserve release, deferred optionals, substitutions, strategies)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.optimization.models import BasketComparisonResponse, CandidateOffer, StrategyResult
from app.optimization.rescue.budget_optimizer import _make_basket_req, _to_item_req
from app.optimization.rescue.models import (
    AlternativeScenario,
    BudgetSnapshot,
    NetRequirementItem,
    RescueOptimizeRequest,
    ShortfallAnalysis,
)
from app.services.martcompare_service import compare_baskets
from app.utils.finance import minor_to_pkr_str


def generate_scenarios(
    request: RescueOptimizeRequest,
    *,
    budget_snapshot: BudgetSnapshot,
    net_requirements: list[NetRequirementItem],
    recommended_basket: StrategyResult | None,
    essential_min_basket: StrategyResult | None,
    full_target_cmp: BasketComparisonResponse | None,
    shortfall: ShortfallAnalysis,
    deferred_products: list[str],
    db: Session | None = None,
    household_id: str | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    reference_date: date | None = None,
) -> list[AlternativeScenario]:
    """Generate distinct, genuinely calculated alternative scenarios without duplicating identical plans."""
    scenarios: list[AlternativeScenario] = []
    seen_signatures: set[tuple] = set()
    avail = budget_snapshot.max_affordable_new_spending_minor

    def _add_if_unique(sc: AlternativeScenario) -> None:
        sig = (
            sc.estimated_total_minor,
            tuple(sorted(sc.selected_stores)),
            tuple(sorted(sc.deferred_products)),
            sc.uses_reserve_release,
            sc.uses_substitutions,
        )
        if sig in seen_signatures:
            return
        seen_signatures.add(sig)
        scenarios.append(sc)

    # Record recommended basket signature first so alternatives are genuinely distinct
    if recommended_basket is not None:
        seen_signatures.add(
            (
                recommended_basket.estimated_total_minor,
                tuple(sorted(s.store_name for s in recommended_basket.stores)),
                tuple(sorted(deferred_products)),
                False,
                False,
            )
        )

    # Scenario 1: Lowest-Cost Multi-Store vs Convenience Single-Store (if distinct from recommended)
    if full_target_cmp is not None:
        for sid, title, strat in (
            ("lowest_cost_multi_store", "Lowest-Cost Eligible Strategy", full_target_cmp.multi_store),
            ("convenience_single_store", "Convenience Single-Store Strategy", full_target_cmp.single_store),
        ):
            if strat.stores:
                tot = strat.estimated_total_minor
                _add_if_unique(
                    AlternativeScenario(
                        scenario_id=sid,
                        title=title,
                        description=strat.explanation,
                        estimated_total_minor=tot,
                        estimated_total_pkr=minor_to_pkr_str(tot) if tot is not None else None,
                        budget_difference_minor=(avail - tot) if tot is not None else None,
                        essential_coverage_pct=strat.coverage.line_coverage_percentage,
                        target_coverage_pct=strat.coverage.line_coverage_percentage,
                        selected_stores=[s.store_name for s in strat.stores],
                        required_approvals=["Confirm shopping strategy"],
                        strategy_result=strat,
                    )
                )

    # Scenario 2: Hypothetical Reserve-Release Scenario (only when shortfall exists & reserve > 0)
    if shortfall.has_shortfall and budget_snapshot.protected_reserve_minor > 0 and essential_min_basket is not None:
        tot = essential_min_basket.estimated_total_minor
        hyp_avail = budget_snapshot.remaining_budget_minor
        _add_if_unique(
            AlternativeScenario(
                scenario_id="reserve_release",
                title="Hypothetical Emergency Reserve Release",
                description=(
                    f"Releasing your PKR {budget_snapshot.protected_reserve_pkr} protected reserve increases "
                    f"available funds to PKR {minor_to_pkr_str(max(0, hyp_avail))}, leaving a shortfall of "
                    f"PKR {shortfall.shortfall_after_reserve_release_pkr}. Requires explicit approval."
                ),
                estimated_total_minor=tot,
                estimated_total_pkr=minor_to_pkr_str(tot) if tot is not None else None,
                budget_difference_minor=(max(0, hyp_avail) - tot) if tot is not None else None,
                essential_coverage_pct=essential_min_basket.coverage.line_coverage_percentage,
                target_coverage_pct=essential_min_basket.coverage.line_coverage_percentage,
                deferred_products=deferred_products,
                selected_stores=[s.store_name for s in essential_min_basket.stores],
                uses_reserve_release=True,
                requires_explicit_approval=True,
                required_approvals=["Explicit approval to release protected emergency reserve"],
                strategy_result=essential_min_basket,
            )
        )

    # Scenario 3: Compatible Brand Substitutions (only if any requirement had strict brand restriction)
    has_brand_lock = any(r.preferred_brand and not r.allow_substitution for r in net_requirements)
    if has_brand_lock:
        active_reqs = [r for r in net_requirements if r.net_target_quantity > 0]
        if active_reqs:
            sub_req = _make_basket_req(
                request,
                [_to_item_req(r, use_min=False) for r in active_reqs],
                allow_brand_substitution=True,
            )
            sub_cmp = compare_baskets(
                sub_req,
                db=db,
                household_id=household_id,
                candidate_offers=candidate_offers,
                reference_date=reference_date,
            )
            sub_strat = sub_cmp.multi_store
            tot = sub_strat.estimated_total_minor
            if tot is not None and (
                recommended_basket is None
                or recommended_basket.estimated_total_minor is None
                or tot < recommended_basket.estimated_total_minor
            ):
                _add_if_unique(
                    AlternativeScenario(
                        scenario_id="brand_substitutions",
                        title="Compatible Alternative Brands",
                        description=(
                            f"Allowing compatible alternative brands reduces estimated total to "
                            f"PKR {minor_to_pkr_str(tot)}. Requires explicit approval before applying."
                        ),
                        estimated_total_minor=tot,
                        estimated_total_pkr=minor_to_pkr_str(tot),
                        budget_difference_minor=avail - tot,
                        essential_coverage_pct=sub_strat.coverage.line_coverage_percentage,
                        target_coverage_pct=sub_strat.coverage.line_coverage_percentage,
                        selected_stores=[s.store_name for s in sub_strat.stores],
                        uses_substitutions=True,
                        requires_explicit_approval=True,
                        required_approvals=["Approve compatible brand substitutions"],
                        strategy_result=sub_strat,
                    )
                )

    return scenarios
