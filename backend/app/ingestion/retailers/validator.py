"""Strict validation rules for retail product and price records."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.ingestion.retailers.base import (
    AVAILABILITY_STATUSES,
    LOCATION_SCOPES,
    RawRetailRecord,
)


@dataclass(frozen=True)
class ValidationResult:
    is_valid: bool
    reasons: tuple[str, ...] = ()


def validate_raw_retail_record(raw: RawRetailRecord) -> ValidationResult:
    reasons: list[str] = []

    if not raw.retailer_name or not raw.retailer_name.strip():
        reasons.append("missing_retailer_name")
    if not raw.retailer_product_id or not raw.retailer_product_id.strip():
        reasons.append("missing_retailer_product_id")
    if not raw.original_product_name or not raw.original_product_name.strip():
        reasons.append("missing_product_name")
    if not raw.city or not raw.city.strip():
        reasons.append("missing_city")
    if raw.location_scope not in LOCATION_SCOPES:
        reasons.append(f"invalid_location_scope:{raw.location_scope}")
    if raw.currency.upper() != "PKR":
        reasons.append(f"unsupported_currency:{raw.currency}")
    if raw.advertised_price_pkr is None or raw.advertised_price_pkr <= Decimal("0"):
        reasons.append("non_positive_advertised_price")
    if raw.advertised_price_pkr is not None and raw.advertised_price_pkr > Decimal("500000"):
        reasons.append("implausible_price_above_500k_pkr")
    if raw.regular_price_pkr is not None and raw.regular_price_pkr <= Decimal("0"):
        reasons.append("non_positive_regular_price")
    if raw.promo_price_pkr is not None and raw.promo_price_pkr <= Decimal("0"):
        reasons.append("non_positive_promo_price")
    if (
        raw.regular_price_pkr is not None
        and raw.promo_price_pkr is not None
        and raw.promo_price_pkr > raw.regular_price_pkr
    ):
        reasons.append("promo_price_exceeds_regular_price")
    if raw.availability.lower() not in AVAILABILITY_STATUSES:
        reasons.append(f"invalid_availability:{raw.availability}")
    if raw.offer_start and raw.offer_end and raw.offer_end < raw.offer_start:
        reasons.append("offer_end_before_offer_start")
    if raw.package_quantity is not None and raw.package_quantity <= Decimal("0"):
        reasons.append("non_positive_package_quantity")
    if raw.minimum_quantity is not None and raw.minimum_quantity <= Decimal("0"):
        reasons.append("non_positive_minimum_quantity")

    return ValidationResult(is_valid=len(reasons) == 0, reasons=tuple(reasons))
