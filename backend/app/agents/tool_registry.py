"""Centralized typed tool registry assembling all 6 ADK tool groups."""

from __future__ import annotations

from typing import Any, Callable

from app.tools.adaptive_tools import build_adaptive_tools
from app.tools.analytics_tools import build_analytics_tools
from app.tools.context import ToolExecutionContext
from app.tools.haqcheck_tools import build_haqcheck_tools
from app.tools.household_tools import build_household_tools
from app.tools.market_tools import build_market_tools
from app.tools.optimization_tools import build_optimization_tools
from app.tools.plan_tools import build_plan_tools
from app.tools.retailer_tools import build_retailer_tools

TOOL_GROUP_CATALOG: list[dict[str, Any]] = [
    {
        "group": "household_intelligence",
        "classification": "READ_ONLY / CALCULATE",
        "tools": [
            "get_household_state",
            "get_remaining_budget",
            "get_pantry_inventory",
            "get_grocery_requirements",
            "calculate_net_requirements",
            "get_confirmed_purchase_summary",
        ],
    },
    {
        "group": "market_intelligence",
        "classification": "READ_ONLY",
        "tools": [
            "get_supported_cities",
            "get_pbs_prices",
            "get_pbs_price_history",
            "get_applicable_notified_prices",
            "get_price_source_status",
        ],
    },
    {
        "group": "retail_intelligence",
        "classification": "READ_ONLY",
        "tools": [
            "get_supported_retailers",
            "search_retail_products",
            "get_confirmed_kiryana_quotations",
        ],
    },
    {
        "group": "shopping_optimization",
        "classification": "CALCULATE / CREATE_PROPOSAL",
        "tools": ["optimize_grocery_basket", "compare_baskets"],
    },
    {
        "group": "consumer_protection",
        "classification": "READ_ONLY / WRITE_AUDIT_OR_DRAFT",
        "tools": [
            "get_confirmed_receipt_summary",
            "verify_confirmed_receipt",
            "get_receipt_evidence_report",
            "prepare_complaint_draft",
        ],
    },
    {
        "group": "plan_management",
        "classification": "READ_ONLY / REQUIRES_CONFIRMATION",
        "tools": [
            "get_active_shopping_plan",
            "prepare_plan_approval",
            "prepare_purchase_confirmation",
            "prepare_budget_adjustment",
        ],
    },
    {
        "group": "adaptive_replanning",
        "classification": "READ_ONLY / CALCULATE / REQUIRES_CONFIRMATION",
        "tools": [
            "get_pending_plan_reviews",
            "get_plan_impact_analysis",
            "evaluate_active_plan",
            "prepare_revision_approval",
        ],
    },
    {
        "group": "pricepulse_analytics",
        "classification": "READ_ONLY / CALCULATE",
        "tools": [
            "get_market_price_trends",
            "get_market_movers",
            "compare_city_prices",
            "get_personal_basket_index",
            "get_household_spending_summary",
            "get_purchasing_power_analysis",
            "get_household_analytics_insights",
        ],
    },
]


def build_all_agent_tools(ctx: ToolExecutionContext) -> list[Callable[..., dict[str, Any]]]:
    """Assemble all 33 session-bound, typed ADK tool functions."""
    return [
        *build_household_tools(ctx),
        *build_market_tools(ctx),
        *build_retailer_tools(ctx),
        *build_optimization_tools(ctx),
        *build_haqcheck_tools(ctx),
        *build_plan_tools(ctx),
        *build_adaptive_tools(ctx),
        *build_analytics_tools(ctx),
    ]
