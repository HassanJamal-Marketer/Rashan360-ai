"""Deterministic Plan Difference Engine and Financial Comparison Builder (Sections 20-21).

Rules:
- Compares original approved plan items against remaining/revised allocations.
- Never reports an already-purchased item as removed or deferred (marks NO_LONGER_REQUIRED).
- Never compares a partial basket against a complete basket and calls the difference savings.
- Never counts estimated savings as household income.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.utils.finance import minor_to_pkr_str


def build_plan_diff(
    *,
    original_items: list[dict[str, Any]],
    purchased_quantities: dict[str, Decimal],
    revised_items: list[dict[str, Any]],
    deferred_products: list[str],
    missing_products: list[str],
) -> list[dict[str, Any]]:
    """Produce structured per-product diff entries between original approved and revised plans."""
    orig_by_prod = {it["canonical_product_id"]: it for it in original_items}
    rev_by_prod = {it["canonical_product_id"]: it for it in revised_items}
    deferred_set = set(deferred_products)
    missing_set = set(missing_products)

    all_prods = list(dict.fromkeys([*orig_by_prod.keys(), *rev_by_prod.keys()]))
    diffs: list[dict[str, Any]] = []

    for pid in all_prods:
        orig = orig_by_prod.get(pid)
        rev = rev_by_prod.get(pid)
        purchased_qty = purchased_quantities.get(pid, Decimal("0"))

        if orig is not None and rev is None:
            orig_qty = Decimal(str(orig.get("required_quantity", "0")))
            if purchased_qty >= orig_qty and orig_qty > 0:
                diffs.append(
                    {
                        "canonical_product_id": pid,
                        "change_type": "NO_LONGER_REQUIRED",
                        "previous_cost_minor": orig.get("estimated_cost_minor", 0),
                        "proposed_cost_minor": 0,
                        "financial_impact_minor": -int(orig.get("estimated_cost_minor", 0)),
                        "reason": f"Already fulfilled by confirmed purchase ({purchased_qty.normalize()} {orig.get('unit', '')}); excluded from remaining shopping.",
                        "requires_approval": False,
                    }
                )
            elif pid in deferred_set:
                diffs.append(
                    {
                        "canonical_product_id": pid,
                        "change_type": "DEFERRED",
                        "previous_cost_minor": orig.get("estimated_cost_minor", 0),
                        "proposed_cost_minor": 0,
                        "financial_impact_minor": -int(orig.get("estimated_cost_minor", 0)),
                        "reason": "Optional requirement deferred due to remaining budget constraint.",
                        "requires_approval": True,
                    }
                )
            else:
                diffs.append(
                    {
                        "canonical_product_id": pid,
                        "change_type": "UNAVAILABLE" if pid in missing_set else "DEFERRED",
                        "previous_cost_minor": orig.get("estimated_cost_minor", 0),
                        "proposed_cost_minor": 0,
                        "financial_impact_minor": 0,
                        "reason": "No eligible offer currently available for this product.",
                        "requires_approval": True,
                    }
                )
            continue

        if orig is None and rev is not None:
            diffs.append(
                {
                    "canonical_product_id": pid,
                    "change_type": "NEW_REQUIREMENT",
                    "previous_cost_minor": 0,
                    "proposed_cost_minor": int(rev.get("total_cost_minor", 0)),
                    "financial_impact_minor": int(rev.get("total_cost_minor", 0)),
                    "reason": "Added from updated household requirements.",
                    "requires_approval": True,
                }
            )
            continue

        assert orig is not None and rev is not None
        prev_cost = int(orig.get("estimated_cost_minor", 0))
        new_cost = int(rev.get("total_cost_minor", 0))
        impact = new_cost - prev_cost
        prev_store_key = orig.get("optional_store_id") or orig.get("store_key") or orig.get("store_name")
        new_store_key = rev.get("store_key") or rev.get("store_name")
        prev_store = orig.get("store_name") or orig.get("optional_store_id")
        new_store = rev.get("store_name") or rev.get("store_key")
        prev_qty = Decimal(str(orig.get("purchase_quantity", orig.get("required_quantity", "0"))))
        new_qty = Decimal(str(rev.get("purchased_quantity", "0")))
        prev_brand = (orig.get("brand_name") or "").strip().lower()
        new_brand = (rev.get("brand_name") or "").strip().lower()

        if prev_brand and new_brand and prev_brand != new_brand:
            ctype = "SUBSTITUTION_PROPOSED"
            reason = f"Alternative brand proposed ({orig.get('brand_name')} → {rev.get('brand_name')})."
            req_app = True
        elif prev_store_key and new_store_key and prev_store_key != new_store_key:
            ctype = "STORE_CHANGED"
            reason = f"Eligible store changed ({prev_store} → {new_store})."
            req_app = True
        elif prev_qty != new_qty:
            ctype = "QUANTITY_CHANGED"
            reason = f"Remaining quantity updated ({prev_qty.normalize()} → {new_qty.normalize()})."
            req_app = True
        elif impact != 0:
            ctype = "PRICE_CHANGED"
            direction = "increased" if impact > 0 else "decreased"
            reason = f"Eligible offer cost {direction} by PKR {minor_to_pkr_str(abs(impact))}."
            req_app = True
        else:
            ctype = "UNCHANGED"
            reason = "No material change in store, quantity, or price."
            req_app = False

        diffs.append(
            {
                "canonical_product_id": pid,
                "change_type": ctype,
                "previous_store": prev_store,
                "proposed_store": new_store,
                "previous_cost_minor": prev_cost,
                "previous_cost_pkr": minor_to_pkr_str(prev_cost),
                "proposed_cost_minor": new_cost,
                "proposed_cost_pkr": minor_to_pkr_str(new_cost),
                "financial_impact_minor": impact,
                "financial_impact_pkr": minor_to_pkr_str(impact),
                "reason": reason,
                "requires_approval": req_app,
            }
        )

    return diffs


def build_financial_comparison(
    *,
    original_approved_total_minor: int,
    original_remaining_cost_minor: int,
    updated_original_remaining_cost_minor: int | None,
    revised_remaining_cost_minor: int | None,
    actual_remaining_budget_minor: int,
    protected_reserve_minor: int,
    same_basket_completeness: bool,
) -> dict[str, Any]:
    """Build exact integer-paisa financial comparison without comparing partial vs complete baskets."""
    available_planning_minor = max(0, actual_remaining_budget_minor - protected_reserve_minor)
    projected_remaining_minor = (
        actual_remaining_budget_minor - revised_remaining_cost_minor
        if revised_remaining_cost_minor is not None
        else None
    )
    projected_unallocated_minor = (
        available_planning_minor - revised_remaining_cost_minor
        if revised_remaining_cost_minor is not None
        else None
    )
    remaining_shortfall_minor = (
        max(0, revised_remaining_cost_minor - available_planning_minor)
        if revised_remaining_cost_minor is not None
        else 0
    )
    original_updated_shortfall_minor = (
        max(0, updated_original_remaining_cost_minor - available_planning_minor)
        if updated_original_remaining_cost_minor is not None
        else 0
    )

    # Savings ONLY calculated when comparing compatible complete updated baseline vs revised basket
    estimated_savings_minor: int | None = None
    if (
        same_basket_completeness
        and updated_original_remaining_cost_minor is not None
        and revised_remaining_cost_minor is not None
    ):
        estimated_savings_minor = max(
            0, updated_original_remaining_cost_minor - revised_remaining_cost_minor
        )

    return {
        "original_approved_total_minor": original_approved_total_minor,
        "original_approved_total_pkr": minor_to_pkr_str(original_approved_total_minor),
        "original_remaining_cost_minor": original_remaining_cost_minor,
        "original_remaining_cost_pkr": minor_to_pkr_str(original_remaining_cost_minor),
        "updated_original_remaining_cost_minor": updated_original_remaining_cost_minor,
        "updated_original_remaining_cost_pkr": (
            minor_to_pkr_str(updated_original_remaining_cost_minor)
            if updated_original_remaining_cost_minor is not None
            else None
        ),
        "revised_remaining_cost_minor": revised_remaining_cost_minor,
        "revised_remaining_cost_pkr": (
            minor_to_pkr_str(revised_remaining_cost_minor)
            if revised_remaining_cost_minor is not None
            else None
        ),
        "actual_remaining_budget_minor": actual_remaining_budget_minor,
        "actual_remaining_budget_pkr": minor_to_pkr_str(actual_remaining_budget_minor),
        "protected_reserve_minor": protected_reserve_minor,
        "protected_reserve_pkr": minor_to_pkr_str(protected_reserve_minor),
        "available_planning_minor": available_planning_minor,
        "available_planning_pkr": minor_to_pkr_str(available_planning_minor),
        "projected_remaining_budget_minor": projected_remaining_minor,
        "projected_remaining_budget_pkr": (
            minor_to_pkr_str(projected_remaining_minor)
            if projected_remaining_minor is not None
            else None
        ),
        "projected_unallocated_minor": projected_unallocated_minor,
        "projected_unallocated_pkr": (
            minor_to_pkr_str(projected_unallocated_minor)
            if projected_unallocated_minor is not None
            else None
        ),
        "original_updated_shortfall_minor": original_updated_shortfall_minor,
        "original_updated_shortfall_pkr": minor_to_pkr_str(original_updated_shortfall_minor),
        "remaining_shortfall_minor": remaining_shortfall_minor,
        "remaining_shortfall_pkr": minor_to_pkr_str(remaining_shortfall_minor),
        "estimated_savings_minor": estimated_savings_minor,
        "estimated_savings_pkr": (
            minor_to_pkr_str(estimated_savings_minor)
            if estimated_savings_minor is not None
            else None
        ),
        "note": (
            "Estimated savings are calculated strictly against a compatible updated baseline and "
            "are NOT counted as household income. Approving a plan never deducts actual spending."
        ),
    }
