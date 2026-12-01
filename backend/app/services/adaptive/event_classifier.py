"""Deterministic event relevance classifier for adaptive replanning.

Prevents unnecessary plan revisions and infinite revision loops:
- Lifecycle echo events (PLAN_IMPACT_DETECTED, PLAN_REVISION_*) are ALWAYS ignored as triggers.
- Wrong-city or unrelated-product retail price updates are ignored with an explicit reason.
- PBS statistical updates (PRICE_SNAPSHOT_IMPORTED) are market-information notices only and
  NEVER overwrite purchasable retailer prices.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.models.planning import HouseholdEvent

# Events that can materially affect an active approved shopping plan
RELEVANT_TRIGGER_TYPES = {
    "BUDGET_ADJUSTED",
    "BUDGET_CYCLE_UPDATED",
    "PURCHASE_CONFIRMED",
    "PANTRY_UPDATED",
    "REQUIREMENT_UPDATED",
    "RETAIL_PRICE_SNAPSHOT_IMPORTED",
    "QUOTATION_CONFIRMED",
    "QUOTATION_UPDATED",
    "QUOTATION_EXPIRED",
    "PLAN_REVIEW_REQUESTED",
}

# Lifecycle / audit events that must NEVER re-trigger replanning (loop prevention)
NON_TRIGGER_TYPES = {
    "BUDGET_CREATED",
    "PLAN_APPROVED",
    "PLAN_IMPACT_DETECTED",
    "PLAN_REVISION_PROPOSED",
    "PLAN_REVISION_APPROVED",
    "PLAN_REVISION_REJECTED",
    "PLAN_REVISION_SUPERSEDED",
    "RECEIPT_CONFIRMED",
    "RECEIPT_AUDITED",
    "RECEIPT_LINKED_TO_PURCHASE",
}


@dataclass(frozen=True)
class RelevanceDecision:
    should_evaluate_plan: bool
    is_pbs_market_notice: bool
    reason: str


def classify_event_relevance(
    event: HouseholdEvent,
    *,
    household_city_id: str | None,
    plan_product_ids: set[str],
    has_approved_plan: bool,
) -> RelevanceDecision:
    """Deterministically decide whether a HouseholdEvent requires evaluating the active plan."""
    etype = event.event_type

    if etype in NON_TRIGGER_TYPES:
        return RelevanceDecision(
            should_evaluate_plan=False,
            is_pbs_market_notice=False,
            reason=f"Event '{etype}' is a lifecycle/audit record and does not trigger replanning.",
        )

    if etype == "PRICE_SNAPSHOT_IMPORTED":
        return RelevanceDecision(
            should_evaluate_plan=False,
            is_pbs_market_notice=True,
            reason=(
                "PBS statistical benchmark update recorded as market information only; "
                "PBS statistics never overwrite purchasable retailer offer prices."
            ),
        )

    if not has_approved_plan:
        return RelevanceDecision(
            should_evaluate_plan=False,
            is_pbs_market_notice=False,
            reason="Household has no active approved shopping plan to evaluate.",
        )

    if etype not in RELEVANT_TRIGGER_TYPES:
        return RelevanceDecision(
            should_evaluate_plan=False,
            is_pbs_market_notice=False,
            reason=f"Event type '{etype}' is not a configured replanning trigger.",
        )

    try:
        payload = json.loads(event.event_payload or "{}")
    except json.JSONDecodeError:
        payload = {}

    if etype == "RETAIL_PRICE_SNAPSHOT_IMPORTED":
        ev_city = (payload.get("city_id") or "").strip().lower()
        if ev_city and household_city_id and ev_city != household_city_id.strip().lower():
            return RelevanceDecision(
                should_evaluate_plan=False,
                is_pbs_market_notice=False,
                reason=f"Retail price update is for city '{ev_city}', not household city '{household_city_id}'.",
            )
        ev_products = set(payload.get("affected_product_ids") or [])
        single_prod = payload.get("canonical_product_id")
        if single_prod:
            ev_products.add(single_prod)
        if ev_products and plan_product_ids and not (ev_products & plan_product_ids):
            return RelevanceDecision(
                should_evaluate_plan=False,
                is_pbs_market_notice=False,
                reason="Retail price update affects products not present in the approved shopping plan.",
            )

    return RelevanceDecision(
        should_evaluate_plan=True,
        is_pbs_market_notice=False,
        reason=f"Event '{etype}' is relevant to the household's active approved shopping plan.",
    )
