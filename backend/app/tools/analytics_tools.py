"""Phase 11 Typed ADK Analytics Tools (Sections 27–28).

All tools resolve household identity strictly from trusted `ctx.household_id`,
return compact deterministic payloads with source references, and never perform
arithmetic in the LLM.
"""

from __future__ import annotations

from typing import Any, Callable

from app.services.analytics.basket_index import (
    calculate_personal_basket_index,
    list_personal_baskets,
)
from app.services.analytics.city_comparison import compare_city_prices as svc_compare_cities
from app.services.analytics.market_trends import (
    get_market_movers as svc_market_movers,
    get_market_price_trends as svc_market_trends,
)
from app.services.analytics.spending_analytics import (
    generate_household_insights as svc_generate_insights,
    get_confirmed_spending_summary as svc_spending_summary,
)
from app.tools.context import ToolExecutionContext


def build_analytics_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Build 7 compact session-bound ADK analytics tools."""

    def get_market_price_trends(
        city_id: str = "lahore",
        product_id: str = "wheat_flour",
        price_kind: str = "PBS_AVERAGE",
    ) -> dict[str, Any]:
        """Get authentic historical price trends (min/avg/max) and exact period changes for a commodity and city."""
        return ctx.execute_tracked(
            "get_market_price_trends",
            lambda: svc_market_trends(
                ctx.db,
                city_id=city_id,
                product_id=product_id,
                price_kind=price_kind,
            ),
            summary_builder=lambda r: (
                f"Retrieved {r.get('observation_count', 0)} {price_kind} observation(s) for "
                f"{r.get('product_name', product_id)} in {r.get('city_name', city_id)}."
            ),
        )

    def get_market_movers(
        city_id: str = "lahore",
        price_kind: str = "PBS_AVERAGE",
        limit: int = 5,
    ) -> dict[str, Any]:
        """Rank the largest comparable grocery price increases, decreases, and unchanged items in a city."""
        bounded = max(1, min(int(limit), 10))
        return ctx.execute_tracked(
            "get_market_movers",
            lambda: svc_market_movers(
                ctx.db,
                city_id=city_id,
                price_kind=price_kind,
                limit=bounded,
            ),
            summary_builder=lambda r: (
                f"Ranked {r.get('comparable_count', 0)} comparable commodities in {r.get('city_name', city_id)} "
                f"({r.get('baseline_date')} to {r.get('current_date')})."
            ),
        )

    def compare_city_prices(
        product_id: str = "white_sugar",
        reference_city_id: str = "lahore",
        price_kind: str = "PBS_AVERAGE",
        cities_csv: str = "",
    ) -> dict[str, Any]:
        """Compare observed PBS prices for one commodity across verified Pakistani cities on the same date."""
        city_list = [c.strip().lower() for c in cities_csv.split(",") if c.strip()][:12] if cities_csv else None

        def _run() -> dict[str, Any]:
            res = svc_compare_cities(
                ctx.db,
                product_id=product_id,
                reference_city_id=reference_city_id,
                price_kind=price_kind,
                city_ids=city_list,
            )
            if len(res["cities"]) > 10 and not city_list:
                ref_row = [c for c in res["cities"] if c["is_reference_city"]]
                compact = res["cities"][:9]
                if ref_row and ref_row[0] not in compact:
                    compact.append(ref_row[0])
                res = {**res, "cities": compact, "truncated_for_brevity": True}
            return res

        return ctx.execute_tracked(
            "compare_city_prices",
            _run,
            summary_builder=lambda r: (
                f"Compared {r.get('product_name', product_id)} ({price_kind}) across "
                f"{r.get('city_count', 0)} cities on {r.get('observation_date')}."
            ),
        )

    def get_personal_basket_index(basket_id: str = "") -> dict[str, Any]:
        """Calculate the household's personal fixed-quantity grocery basket inflation, item contributions, and coverage."""
        def _run() -> dict[str, Any]:
            baskets = list_personal_baskets(ctx.db, household_id=ctx.household_id)
            if not baskets:
                return {"available": False, "reason": "No personal grocery basket saved for this household."}
            target_id = basket_id.strip() or baskets[0]["id"]
            return calculate_personal_basket_index(ctx.db, household_id=ctx.household_id, basket_id=target_id)

        return ctx.execute_tracked(
            "get_personal_basket_index",
            _run,
            summary_builder=lambda r: (
                f"Computed personal basket '{r.get('basket_name', 'none')}' "
                f"(coverage={r.get('coverage', {}).get('coverage_pct', 'N/A')}%)."
            ),
        )

    def get_household_spending_summary() -> dict[str, Any]:
        """Get reconciled confirmed grocery spending, category breakdown, opening spending, budget utilization, and pace."""
        return ctx.execute_tracked(
            "get_household_spending_summary",
            lambda: svc_spending_summary(ctx.db, household_id=ctx.household_id),
            summary_builder=lambda r: (
                f"Retrieved confirmed spending summary (accounted=PKR "
                f"{r.get('spending', {}).get('total_accounted_spending_pkr', '0.00')}, "
                f"confirmed_purchases={r.get('spending', {}).get('confirmed_purchase_count', 0)})."
            ),
        )

    def get_purchasing_power_analysis(basket_id: str = "") -> dict[str, Any]:
        """Calculate fixed-budget purchasing power change and loss for the household's personal grocery basket."""
        def _run() -> dict[str, Any]:
            baskets = list_personal_baskets(ctx.db, household_id=ctx.household_id)
            if not baskets:
                return {"available": False, "reason": "No personal grocery basket saved for this household."}
            target_id = basket_id.strip() or baskets[0]["id"]
            res = calculate_personal_basket_index(ctx.db, household_id=ctx.household_id, basket_id=target_id)
            pp = res["full_basket"]["purchasing_power"] if res["full_basket"]["available"] else None
            return {
                "basket_id": res["basket_id"],
                "basket_name": res["basket_name"],
                "coverage": res["coverage"],
                "purchasing_power": pp,
                "matched_subset_purchasing_power": (
                    res["matched_subset"]["purchasing_power"] if res["matched_subset"] else None
                ),
            }

        return ctx.execute_tracked(
            "get_purchasing_power_analysis",
            _run,
            summary_builder=lambda r: f"Computed purchasing power analysis for '{r.get('basket_name', 'none')}'.",
        )

    def get_household_analytics_insights() -> dict[str, Any]:
        """Return deterministic rule-based insights summarizing budget utilization, basket inflation, and market movers."""
        return ctx.execute_tracked(
            "get_household_analytics_insights",
            lambda: svc_generate_insights(ctx.db, household_id=ctx.household_id),
            summary_builder=lambda r: f"Generated {r.get('insight_count', 0)} deterministic household analytics insight(s).",
        )

    return [
        get_market_price_trends,
        get_market_movers,
        compare_city_prices,
        get_personal_basket_index,
        get_household_spending_summary,
        get_purchasing_power_analysis,
        get_household_analytics_insights,
    ]
