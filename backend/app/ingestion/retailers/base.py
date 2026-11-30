"""Phase 5 reusable retailer connector architecture, data contracts, and offer logic."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

LOCATION_SCOPES = frozenset(
    {
        "BRANCH_VERIFIED",
        "CITY_VERIFIED",
        "DELIVERY_AREA_VERIFIED",
        "NATIONAL_ONLINE",
        "LOCATION_UNKNOWN",
    }
)

AVAILABILITY_STATUSES = frozenset({"available", "unavailable", "unknown"})

RETAILER_APPROVED_DOMAINS = frozenset({"www.getavenzo.com", "getavenzo.com"})


@dataclass(frozen=True)
class RetailerCoverage:
    retailer_id: str
    retailer_name: str
    access_class: str  # A, B, C, D, E
    supported_cities: tuple[str, ...]
    location_scope: str
    supported_catalogue_types: tuple[str, ...]
    access_policy_summary: str


@dataclass(frozen=True)
class RawRetailRecord:
    """Raw record extracted from an authorized retailer source or manual CSV/JSON."""

    retailer_name: str
    retailer_product_id: str
    original_product_name: str
    city: str
    location_scope: str
    advertised_price_pkr: Decimal
    observation_date: date
    currency: str = "PKR"
    store_name: str | None = None
    brand: str | None = None
    category_hint: str | None = None
    specification: str | None = None
    grade: str | None = None
    package_quantity: Decimal | None = None
    package_unit: str | None = None
    package_count: int = 1
    barcode: str | None = None
    regular_price_pkr: Decimal | None = None
    promo_price_pkr: Decimal | None = None
    availability: str = "unknown"
    offer_start: date | None = None
    offer_end: date | None = None
    offer_conditions: str | None = None
    minimum_quantity: Decimal | None = None
    is_membership_only: bool = False
    is_coupon_dependent: bool = False
    product_url: str | None = None
    source_document_reference: str | None = None
    verification_status: str = "retailer_advertised"


@dataclass(frozen=True)
class NormalizedRetailRecord:
    raw: RawRetailRecord
    canonical_product_id: str | None
    match_classification: str
    match_requires_confirmation: bool
    normalized_brand: str | None
    package_quantity: Decimal
    package_unit: str
    package_count: int
    normalized_quantity: Decimal
    normalized_unit: str
    amount_minor: int
    regular_amount_minor: int | None
    promo_amount_minor: int | None
    normalized_unit_price: Decimal


@dataclass(frozen=True)
class OfferEvaluation:
    is_promotional: bool
    is_currently_active: bool
    is_expired: bool
    is_future: bool
    is_conditional: bool
    discount_amount_minor: int | None
    discount_percentage: Decimal | None
    eligibility_note: str


@dataclass
class RetailImportSummary:
    data_source_id: str
    retailer_name: str
    parser_version: str
    status: str
    source_document_id: str | None = None
    ingestion_run_id: str | None = None
    records_processed: int = 0
    records_inserted: int = 0
    records_updated: int = 0
    records_skipped_duplicate: int = 0
    records_rejected: int = 0
    unmapped_review_count: int = 0
    price_changes_detected: int = 0
    dry_run: bool = False
    rejected_rows: list[dict[str, Any]] = field(default_factory=list)
    unmapped_rows: list[dict[str, Any]] = field(default_factory=list)
    error_summary: str | None = None


def evaluate_promotional_offer(
    *,
    advertised_minor: int,
    regular_minor: int | None,
    promo_minor: int | None,
    offer_start: date | None,
    offer_end: date | None,
    minimum_quantity: Decimal | None = None,
    is_membership_only: bool = False,
    is_coupon_dependent: bool = False,
    offer_conditions: str | None = None,
    reference_date: date | None = None,
) -> OfferEvaluation:
    """Deterministically evaluate promotional offer status and discount without inventing regular prices."""
    today = reference_date or date.today()
    effective_promo = promo_minor if promo_minor is not None else None
    is_promo = (
        effective_promo is not None
        or (regular_minor is not None and advertised_minor < regular_minor)
        or offer_start is not None
        or offer_end is not None
        or is_membership_only
        or is_coupon_dependent
        or bool(offer_conditions)
    )

    is_expired = offer_end is not None and today > offer_end
    is_future = offer_start is not None and today < offer_start
    is_active = not is_expired and not is_future

    is_conditional = (
        is_membership_only
        or is_coupon_dependent
        or (minimum_quantity is not None and minimum_quantity > Decimal("1"))
        or bool(offer_conditions)
    )

    # Never fabricate regular_minor or calculate % discount from an unknown original price
    discount_amount: int | None = None
    discount_pct: Decimal | None = None
    compare_price = effective_promo if effective_promo is not None else advertised_minor
    if regular_minor is not None and regular_minor > 0 and compare_price < regular_minor:
        discount_amount = regular_minor - compare_price
        discount_pct = (
            (Decimal(discount_amount) * Decimal("100")) / Decimal(regular_minor)
        ).quantize(Decimal("0.01"))

    notes: list[str] = []
    if is_expired:
        notes.append(f"Expired on {offer_end.isoformat()}")
    elif is_future:
        notes.append(f"Starts on {offer_start.isoformat()}")
    if is_membership_only:
        notes.append("Membership-only eligibility")
    if is_coupon_dependent:
        notes.append("Coupon required")
    if minimum_quantity is not None and minimum_quantity > Decimal("1"):
        notes.append(f"Minimum quantity: {minimum_quantity}")
    if offer_conditions:
        notes.append(offer_conditions.strip())
    if is_promo and regular_minor is None:
        notes.append("Regular price not published; discount percentage not calculated")

    return OfferEvaluation(
        is_promotional=is_promo,
        is_currently_active=is_active,
        is_expired=is_expired,
        is_future=is_future,
        is_conditional=is_conditional,
        discount_amount_minor=discount_amount,
        discount_percentage=discount_pct,
        eligibility_note="; ".join(notes) if notes else "Standard advertised price",
    )


class RetailerConnector(ABC):
    """Abstract contract for authorized retailer price connectors."""

    connector_id: str
    retailer_id: str
    retailer_name: str
    data_source_id: str
    parser_version: str
    access_class: str

    @abstractmethod
    def get_coverage(self) -> RetailerCoverage:
        """Return verified city, scope, and access-policy metadata."""

    @abstractmethod
    def discover_catalogue(self, max_items: int = 30) -> list[str]:
        """Discover authorized public product URLs or catalogue documents."""

    @abstractmethod
    def fetch_and_parse(self, urls: list[str] | None = None, max_items: int = 30) -> tuple[list[RawRetailRecord], str, bytes]:
        """Fetch authorized catalogue content and parse into RawRetailRecords plus (source_ref, raw_bytes)."""
