"""Deterministic OfferEligibilityService for Phase 6 MartCompare."""

from __future__ import annotations

from datetime import date

from app.optimization.models import (
    BasketItemRequest,
    CandidateOffer,
    OfferEligibilityResult,
)

PURCHASABLE_PRICE_KINDS = frozenset({"RETAILER_ADVERTISED", "USER_REPORTED_QUOTATION"})
BENCHMARK_PRICE_KINDS = frozenset({"PBS_MINIMUM", "PBS_AVERAGE", "PBS_MAXIMUM", "NOTIFIED_MAXIMUM"})
VERIFIED_LOCATION_SCOPES = frozenset({"BRANCH_VERIFIED", "CITY_VERIFIED", "DELIVERY_AREA_VERIFIED"})


class OfferEligibilityService:
    """Evaluates whether a candidate offer is ELIGIBLE, CONDITIONAL, INELIGIBLE, or INSUFFICIENT_INFORMATION."""

    def evaluate(
        self,
        offer: CandidateOffer,
        item_req: BasketItemRequest,
        *,
        city_id: str,
        required_normalized_unit: str,
        excluded_stores: set[str] | None = None,
        max_data_age_days: int = 14,
        allow_unknown_stock: bool = True,
        allow_conditional_offers: bool = False,
        allow_unverified_location: bool = False,
        reference_date: date | None = None,
    ) -> OfferEligibilityResult:
        today = reference_date or date.today()
        reasons: list[str] = []
        conditional_reasons: list[str] = []
        insufficient_reasons: list[str] = []

        # 1. Never treat PBS or notified maximum as a purchasable offer
        if offer.price_kind in BENCHMARK_PRICE_KINDS:
            reasons.append("BENCHMARK_NOT_PURCHASABLE")
        elif offer.price_kind not in PURCHASABLE_PRICE_KINDS:
            reasons.append("UNSUPPORTED_PRICE_KIND")

        # 2. Unconfirmed private quotation
        if offer.is_private_quotation and not offer.quotation_confirmed:
            reasons.append("UNCONFIRMED_QUOTATION")

        # 3. Excluded store
        if excluded_stores and offer.store_key in excluded_stores:
            reasons.append("STORE_EXCLUDED")

        # 4. City check
        if offer.city_id.lower() != city_id.lower():
            reasons.append("WRONG_CITY")

        # 5. Location scope check
        if offer.location_scope not in VERIFIED_LOCATION_SCOPES:
            if not allow_unverified_location:
                reasons.append("LOCATION_UNVERIFIED")
            else:
                conditional_reasons.append("LOCATION_UNVERIFIED")

        # 6. Product identity & match classification
        if offer.canonical_product_id != item_req.product_id:
            reasons.append("INCOMPATIBLE_PRODUCT")
        if offer.match_classification in {"INCOMPATIBLE", "UNMATCHED"}:
            reasons.append("INCOMPATIBLE_PRODUCT")
        elif offer.match_classification == "POSSIBLE_MATCH" and not item_req.allow_substitution:
            reasons.append("INCOMPATIBLE_PRODUCT")

        # 7. Brand restriction
        if item_req.preferred_brand and not item_req.allow_substitution:
            pref = item_req.preferred_brand.strip().lower()
            off_brand = (offer.brand_name or "").strip().lower()
            if not off_brand or pref not in off_brand:
                reasons.append("BRAND_NOT_ALLOWED")

        # 8. Unit dimension compatibility & valid package size
        if offer.package_quantity <= 0 or offer.normalized_quantity <= 0:
            insufficient_reasons.append("UNKNOWN_PACKAGE_SIZE")
        if offer.normalized_unit != required_normalized_unit:
            reasons.append("INCOMPATIBLE_UNIT_DIMENSION")

        # 9. Offer validity dates (expired / future)
        if offer.validity_end is not None and today > offer.validity_end:
            reasons.append("EXPIRED_OFFER")
        if offer.validity_start is not None and today < offer.validity_start:
            reasons.append("FUTURE_OFFER")

        # 10. Data freshness / staleness
        age_days = (today - offer.observation_date).days
        if age_days > max_data_age_days:
            reasons.append("STALE_PRICE")

        # 11. Availability / stock
        avail = offer.availability_status.lower()
        if avail == "unavailable":
            reasons.append("OUT_OF_STOCK")
        elif avail == "unknown":
            if not allow_unknown_stock:
                insufficient_reasons.append("UNKNOWN_STOCK")
            else:
                conditional_reasons.append("UNKNOWN_STOCK")

        # 12. Membership / coupon conditions
        if offer.is_membership_only:
            if not allow_conditional_offers:
                reasons.append("MEMBERSHIP_REQUIRED")
            else:
                conditional_reasons.append("MEMBERSHIP_REQUIRED")
        if offer.is_coupon_dependent:
            if not allow_conditional_offers:
                reasons.append("COUPON_REQUIRED")
            else:
                conditional_reasons.append("COUPON_REQUIRED")

        if reasons:
            return OfferEligibilityResult(
                observation_id=offer.observation_id,
                status="INELIGIBLE",
                reason_codes=reasons + insufficient_reasons + conditional_reasons,
                explanation=f"Offer excluded: {', '.join(reasons)}.",
            )
        if insufficient_reasons:
            return OfferEligibilityResult(
                observation_id=offer.observation_id,
                status="INSUFFICIENT_INFORMATION",
                reason_codes=insufficient_reasons + conditional_reasons,
                explanation=f"Insufficient offer information: {', '.join(insufficient_reasons)}.",
            )
        if conditional_reasons:
            return OfferEligibilityResult(
                observation_id=offer.observation_id,
                status="CONDITIONAL",
                reason_codes=conditional_reasons,
                explanation=f"Offer is conditional ({', '.join(conditional_reasons)}).",
            )
        return OfferEligibilityResult(
            observation_id=offer.observation_id,
            status="ELIGIBLE",
            reason_codes=[],
            explanation="Offer is eligible for basket optimization.",
        )
