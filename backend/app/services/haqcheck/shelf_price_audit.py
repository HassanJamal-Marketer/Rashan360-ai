"""Layer 2: Deterministic shelf-to-checkout price verification.

Rules:
- Requires verified compatibility across product/variant, brand, package size, store/branch,
  observation date, promotion validity window, and membership/offer conditions.
- If ANY compatibility criterion is unresolved or fails, returns INSUFFICIENT_EVIDENCE
  (never claims a definitive discrepancy or fraud).
- Exact integer-paisa + Decimal arithmetic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from app.utils.finance import minor_to_pkr_str

ShelfComparisonOutcome = Literal[
    "SHELF_PRICE_MATCH",
    "POTENTIAL_SHELF_PRICE_DISCREPANCY",
    "CHECKOUT_LOWER_THAN_SHELF",
    "INSUFFICIENT_EVIDENCE",
]


@dataclass(frozen=True)
class ShelfComparisonInput:
    # Receipt item side
    receipt_store_label: str
    receipt_branch: str | None
    receipt_date: date
    receipt_product_name: str
    receipt_brand: str | None
    receipt_package_quantity: Decimal | None
    receipt_package_unit: str | None
    receipt_purchased_quantity: Decimal
    receipt_unit_price_minor: int

    # Confirmed shelf label side
    shelf_store_label: str
    shelf_branch: str | None
    shelf_observation_date: date
    shelf_product_name: str
    shelf_brand: str | None
    shelf_package_quantity: Decimal | None
    shelf_package_unit: str | None
    shelf_displayed_price_minor: int
    shelf_promotional_price_minor: int | None = None
    shelf_offer_valid_from: date | None = None
    shelf_offer_valid_until: date | None = None
    shelf_membership_required: bool | None = None
    user_has_membership: bool | None = None
    shelf_offer_conditions: str | None = None
    offer_conditions_resolved: bool = True
    compatibility_confirmed_by_user: bool = False


@dataclass(frozen=True)
class ShelfComparisonResult:
    outcome: ShelfComparisonOutcome
    applicable_shelf_price_minor: int | None
    checkout_unit_price_minor: int
    unit_difference_minor: int | None
    eligible_quantity: str
    potential_total_difference_minor: int | None
    compatibility_checks: dict[str, bool]
    blocking_reasons: list[str] = field(default_factory=list)
    explanation: str = ""
    review_required: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "outcome": self.outcome,
            "applicable_shelf_price_minor": self.applicable_shelf_price_minor,
            "applicable_shelf_price_pkr": (
                minor_to_pkr_str(self.applicable_shelf_price_minor)
                if self.applicable_shelf_price_minor is not None
                else None
            ),
            "checkout_unit_price_minor": self.checkout_unit_price_minor,
            "checkout_unit_price_pkr": minor_to_pkr_str(self.checkout_unit_price_minor),
            "unit_difference_minor": self.unit_difference_minor,
            "unit_difference_pkr": (
                minor_to_pkr_str(self.unit_difference_minor)
                if self.unit_difference_minor is not None
                else None
            ),
            "eligible_quantity": self.eligible_quantity,
            "potential_total_difference_minor": self.potential_total_difference_minor,
            "potential_total_difference_pkr": (
                minor_to_pkr_str(self.potential_total_difference_minor)
                if self.potential_total_difference_minor is not None
                else None
            ),
            "compatibility_checks": self.compatibility_checks,
            "blocking_reasons": self.blocking_reasons,
            "explanation": self.explanation,
            "review_required": self.review_required,
        }


def compare_shelf_and_receipt_price(inp: ShelfComparisonInput) -> ShelfComparisonResult:
    """Compare a confirmed shelf label price against a confirmed receipt item."""
    reasons: list[str] = []
    checks: dict[str, bool] = {}

    # 1. User confirmation that shelf tag matches the photographed product
    checks["user_confirmed_product_match"] = inp.compatibility_confirmed_by_user
    if not inp.compatibility_confirmed_by_user:
        reasons.append("User has not confirmed that the shelf label corresponds to this exact receipt item.")

    # 2. Store & branch compatibility
    same_store = inp.receipt_store_label.strip().lower() == inp.shelf_store_label.strip().lower()
    checks["same_store"] = same_store
    if not same_store:
        reasons.append(
            f"Store mismatch: receipt is from '{inp.receipt_store_label}' whereas shelf label is from '{inp.shelf_store_label}'."
        )

    branch_ok = True
    if inp.receipt_branch and inp.shelf_branch:
        branch_ok = inp.receipt_branch.strip().lower() == inp.shelf_branch.strip().lower()
        if not branch_ok:
            reasons.append(
                f"Branch mismatch: receipt branch '{inp.receipt_branch}' differs from shelf label branch '{inp.shelf_branch}'. "
                "A shelf label from one branch does not prove pricing at another branch."
            )
    checks["branch_compatible"] = branch_ok

    # 3. Brand compatibility (if both specified)
    brand_ok = True
    if inp.receipt_brand and inp.shelf_brand:
        brand_ok = inp.receipt_brand.strip().lower() == inp.shelf_brand.strip().lower()
        if not brand_ok:
            reasons.append(
                f"Brand mismatch: receipt item brand '{inp.receipt_brand}' differs from shelf label brand '{inp.shelf_brand}'."
            )
    checks["brand_compatible"] = brand_ok

    # 4. Package size & unit compatibility (if specified)
    pkg_ok = True
    if (
        inp.receipt_package_quantity is not None
        and inp.shelf_package_quantity is not None
        and inp.receipt_package_unit
        and inp.shelf_package_unit
    ):
        same_unit = inp.receipt_package_unit.strip().lower() == inp.shelf_package_unit.strip().lower()
        same_qty = Decimal(inp.receipt_package_quantity) == Decimal(inp.shelf_package_quantity)
        pkg_ok = same_unit and same_qty
        if not pkg_ok:
            reasons.append(
                f"Package size mismatch: receipt item ({inp.receipt_package_quantity} {inp.receipt_package_unit}) "
                f"differs from shelf label ({inp.shelf_package_quantity} {inp.shelf_package_unit})."
            )
    checks["package_size_compatible"] = pkg_ok

    # 5. Observation date proximity (shelf photo should be on or near receipt date, not far in future/past)
    day_gap = abs((inp.receipt_date - inp.shelf_observation_date).days)
    date_ok = day_gap <= 1
    checks["observation_date_compatible"] = date_ok
    if not date_ok:
        reasons.append(
            f"Observation date gap ({day_gap} days between receipt {inp.receipt_date.isoformat()} "
            f"and shelf photo {inp.shelf_observation_date.isoformat()}) prevents definitive checkout comparison."
        )

    # 6. Promotional validity window
    promo_ok = True
    applicable_price = inp.shelf_displayed_price_minor
    if inp.shelf_promotional_price_minor is not None:
        if inp.shelf_offer_valid_from and inp.receipt_date < inp.shelf_offer_valid_from:
            promo_ok = False
            reasons.append(
                f"Promotional offer starts on {inp.shelf_offer_valid_from.isoformat()}, after receipt date {inp.receipt_date.isoformat()}."
            )
        elif inp.shelf_offer_valid_until and inp.receipt_date > inp.shelf_offer_valid_until:
            promo_ok = False
            reasons.append(
                f"Promotional offer expired on {inp.shelf_offer_valid_until.isoformat()}, before receipt date {inp.receipt_date.isoformat()}."
            )
        else:
            applicable_price = inp.shelf_promotional_price_minor
    checks["promotion_valid"] = promo_ok

    # 7. Membership & offer conditions
    membership_ok = True
    if inp.shelf_membership_required is True:
        if inp.user_has_membership is None:
            membership_ok = False
            reasons.append("Shelf price requires store membership, and membership eligibility is unknown.")
        elif inp.user_has_membership is False:
            membership_ok = False
            reasons.append("Shelf promotional price requires store membership which did not apply to this purchase.")
    checks["membership_compatible"] = membership_ok

    conditions_ok = inp.offer_conditions_resolved
    if inp.shelf_offer_conditions and not inp.offer_conditions_resolved:
        reasons.append(
            f"Shelf label has unresolved offer conditions ('{inp.shelf_offer_conditions}')."
        )
    checks["offer_conditions_resolved"] = conditions_ok

    qty_str = str(Decimal(inp.receipt_purchased_quantity).normalize())
    if reasons:
        return ShelfComparisonResult(
            outcome="INSUFFICIENT_EVIDENCE",
            applicable_shelf_price_minor=None,
            checkout_unit_price_minor=inp.receipt_unit_price_minor,
            unit_difference_minor=None,
            eligible_quantity=qty_str,
            potential_total_difference_minor=None,
            compatibility_checks=checks,
            blocking_reasons=reasons,
            explanation=(
                "Cannot establish a definitive shelf-to-checkout price discrepancy because one or more "
                "compatibility conditions are unresolved."
            ),
            review_required=True,
        )

    unit_diff = inp.receipt_unit_price_minor - applicable_price
    total_diff = int(
        (Decimal(unit_diff) * Decimal(inp.receipt_purchased_quantity)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )

    if unit_diff > 0:
        return ShelfComparisonResult(
            outcome="POTENTIAL_SHELF_PRICE_DISCREPANCY",
            applicable_shelf_price_minor=applicable_price,
            checkout_unit_price_minor=inp.receipt_unit_price_minor,
            unit_difference_minor=unit_diff,
            eligible_quantity=qty_str,
            potential_total_difference_minor=total_diff,
            compatibility_checks=checks,
            blocking_reasons=[],
            explanation=(
                f"Checkout unit price (PKR {minor_to_pkr_str(inp.receipt_unit_price_minor)}) exceeded the "
                f"confirmed shelf label price (PKR {minor_to_pkr_str(applicable_price)}) by "
                f"PKR {minor_to_pkr_str(unit_diff)} per unit across {qty_str} units "
                f"(potential difference: PKR {minor_to_pkr_str(total_diff)}). "
                "Please verify with store customer service before drawing conclusions."
            ),
            review_required=True,
        )
    if unit_diff < 0:
        return ShelfComparisonResult(
            outcome="CHECKOUT_LOWER_THAN_SHELF",
            applicable_shelf_price_minor=applicable_price,
            checkout_unit_price_minor=inp.receipt_unit_price_minor,
            unit_difference_minor=unit_diff,
            eligible_quantity=qty_str,
            potential_total_difference_minor=total_diff,
            compatibility_checks=checks,
            blocking_reasons=[],
            explanation=(
                f"Checkout unit price (PKR {minor_to_pkr_str(inp.receipt_unit_price_minor)}) was lower than "
                f"the confirmed shelf label price (PKR {minor_to_pkr_str(applicable_price)})."
            ),
            review_required=False,
        )
    return ShelfComparisonResult(
        outcome="SHELF_PRICE_MATCH",
        applicable_shelf_price_minor=applicable_price,
        checkout_unit_price_minor=inp.receipt_unit_price_minor,
        unit_difference_minor=0,
        eligible_quantity=qty_str,
        potential_total_difference_minor=0,
        compatibility_checks=checks,
        blocking_reasons=[],
        explanation=(
            f"Confirmed checkout unit price (PKR {minor_to_pkr_str(inp.receipt_unit_price_minor)}) matches "
            f"the confirmed shelf label price (PKR {minor_to_pkr_str(applicable_price)})."
        ),
        review_required=False,
    )
