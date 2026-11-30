"""Typed Pydantic models and constants for the Phase 6 MartCompare optimization engine."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

# Documented solver resource bounds (Section 31)
MAX_BASKET_ITEMS = 40
MAX_CANDIDATE_OFFERS_PER_PRODUCT = 25
MAX_CANDIDATE_STORES = 12
MAX_STORE_SUBSETS = 1_000
MAX_DP_STATES = 20_000
DEFAULT_SOLVER_TIMEOUT_SECONDS = 2.0
DEFAULT_CONVENIENCE_TOLERANCE_MINOR = 10_000  # PKR 100.00
DEFAULT_MAX_DATA_AGE_DAYS = 14
QTY_SCALE = 10_000  # 0.0001 precision scaled integer

SolverStatus = Literal[
    "OPTIMAL",
    "FEASIBLE_NOT_PROVEN_OPTIMAL",
    "INFEASIBLE",
    "INSUFFICIENT_DATA",
    "TIME_LIMIT_REACHED",
]

CostCompleteness = Literal[
    "COMPLETE_ESTIMATED_COST",
    "KNOWN_SUBTOTAL_ONLY",
    "CONDITIONAL_ESTIMATED_COST",
    "INCOMPLETE_BASKET",
]

EligibilityStatus = Literal[
    "ELIGIBLE",
    "CONDITIONAL",
    "INELIGIBLE",
    "INSUFFICIENT_INFORMATION",
]

ShoppingMethod = Literal["IN_STORE", "DELIVERY", "MIXED"]


class BasketItemRequest(BaseModel):
    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    preferred_brand: str | None = Field(default=None, max_length=120)
    required_specification: str | None = Field(default=None, max_length=160)
    allow_substitution: bool = False


class StoreCostAssumption(BaseModel):
    store_key: str = Field(..., min_length=1, max_length=128)
    travel_cost_minor: int | None = Field(default=None, ge=0)
    delivery_fee_minor: int | None = Field(default=None, ge=0)
    minimum_order_minor: int | None = Field(default=None, ge=0)
    free_delivery_threshold_minor: int | None = Field(default=None, ge=0)


class BasketComparisonRequest(BaseModel):
    city_id: str = Field(..., min_length=1, max_length=64)
    items: list[BasketItemRequest] = Field(..., min_length=1, max_length=MAX_BASKET_ITEMS)
    maximum_stores: int = Field(default=2, ge=1, le=5)
    shopping_method: ShoppingMethod = "IN_STORE"
    convenience_tolerance_minor: int = Field(
        default=DEFAULT_CONVENIENCE_TOLERANCE_MINOR, ge=0, le=5_000_000
    )
    preferred_stores: list[str] = Field(default_factory=list)
    excluded_stores: list[str] = Field(default_factory=list)
    store_cost_assumptions: list[StoreCostAssumption] = Field(default_factory=list)
    default_travel_cost_minor: int | None = Field(default=None, ge=0)
    default_delivery_fee_minor: int | None = Field(default=None, ge=0)
    allow_unknown_stock: bool = True
    allow_conditional_offers: bool = False
    allow_unverified_location: bool = False
    max_data_age_days: int = Field(default=DEFAULT_MAX_DATA_AGE_DAYS, ge=1, le=365)
    optional_budget_minor: int | None = Field(default=None, ge=0)
    solver_timeout_seconds: float = Field(
        default=DEFAULT_SOLVER_TIMEOUT_SECONDS, gt=0.05, le=10.0
    )


class ProductComparisonRequest(BaseModel):
    city_id: str = Field(..., min_length=1, max_length=64)
    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    preferred_brand: str | None = Field(default=None, max_length=120)
    allow_substitution: bool = False
    sort_by: Literal["required_cost", "unit_price", "package_price"] = "required_cost"
    max_data_age_days: int = Field(default=DEFAULT_MAX_DATA_AGE_DAYS, ge=1, le=365)
    allow_unknown_stock: bool = True
    allow_conditional_offers: bool = False


class CandidateOffer(BaseModel):
    """Normalized purchasable (or benchmark) offer candidate fed into eligibility and optimization."""

    observation_id: str
    store_key: str  # e.g. store.id or private_shop:{id}
    store_name: str
    retailer_name: str
    city_id: str
    canonical_product_id: str
    original_product_name: str
    brand_name: str | None = None
    specification: str | None = None
    grade: str | None = None
    price_kind: str  # RETAILER_ADVERTISED, USER_REPORTED_QUOTATION, PBS_AVERAGE, NOTIFIED_MAXIMUM...
    amount_minor: int
    regular_amount_minor: int | None = None
    promo_amount_minor: int | None = None
    currency: str = "PKR"
    package_quantity: Decimal
    package_unit: str
    normalized_quantity: Decimal
    normalized_unit: str
    normalized_unit_price: Decimal
    is_variable_weight: bool = False
    observation_date: date
    validity_start: date | None = None
    validity_end: date | None = None
    availability_status: str = "unknown"
    location_scope: str = "CITY_VERIFIED"
    verification_status: str = "unverified"
    match_classification: str = "EXACT_VARIANT"
    is_membership_only: bool = False
    is_coupon_dependent: bool = False
    minimum_quantity: Decimal | None = None
    offer_conditions: str | None = None
    source_reference: str | None = None
    product_url: str | None = None
    is_private_quotation: bool = False
    quotation_confirmed: bool = True
    # Store-level cost metadata (None = unknown, 0 = explicit free)
    store_delivery_fee_minor: int | None = None
    store_minimum_order_minor: int | None = None
    store_free_delivery_threshold_minor: int | None = None


class OfferEligibilityResult(BaseModel):
    observation_id: str
    status: EligibilityStatus
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str


class PackageAllocation(BaseModel):
    observation_id: str
    store_key: str
    store_name: str
    retailer_name: str
    canonical_product_id: str
    original_product_name: str
    brand_name: str | None = None
    source_type: str
    source_reference: str | None = None
    product_url: str | None = None
    observation_date: date
    location_scope: str
    availability_status: str
    offer_conditions: str | None = None
    is_conditional: bool = False
    package_quantity: Decimal
    package_unit: str
    normalized_package_quantity: Decimal
    normalized_unit: str
    package_count: int
    purchased_quantity: Decimal
    package_price_minor: int
    total_cost_minor: int
    normalized_unit_price: Decimal


class ItemPackagePlan(BaseModel):
    product_id: str
    required_quantity: Decimal
    required_unit: str
    normalized_required_quantity: Decimal
    normalized_unit: str
    purchased_quantity: Decimal
    excess_quantity: Decimal
    total_cost_minor: int
    allocations: list[PackageAllocation]
    is_mixed_packages: bool = False
    solver_status: SolverStatus = "OPTIMAL"


class StoreCostBreakdown(BaseModel):
    store_key: str
    store_name: str
    retailer_name: str
    product_subtotal_minor: int
    travel_cost_minor: int | None = None
    delivery_fee_minor: int | None = None
    mandatory_charges_minor: int = 0
    free_delivery_applied: bool = False
    minimum_order_minor: int | None = None
    minimum_order_met: bool = True
    additional_costs_minor: int | None = None  # None if any required cost is unknown
    unknown_cost_fields: list[str] = Field(default_factory=list)
    estimated_store_total_minor: int | None = None
    allocations: list[PackageAllocation] = Field(default_factory=list)


class MissingProductInfo(BaseModel):
    product_id: str
    required_quantity: Decimal
    required_unit: str
    reason: str
    reason_codes: list[str] = Field(default_factory=list)


class CoverageMetrics(BaseModel):
    requested_line_count: int
    fulfilled_line_count: int
    partially_fulfilled_line_count: int = 0
    missing_line_count: int
    line_coverage_percentage: Decimal
    is_complete_basket: bool


class SavingsResult(BaseModel):
    baseline_label: str
    baseline_total_minor: int
    alternative_total_minor: int
    estimated_savings_minor: int
    estimated_savings_pkr: str
    savings_percentage: Decimal | None = None
    is_comparable: bool
    note: str


class StrategyResult(BaseModel):
    strategy: Literal["single_store", "multi_store", "balanced"]
    solver_status: SolverStatus
    cost_completeness: CostCompleteness
    coverage: CoverageMetrics
    store_count: int
    stores: list[StoreCostBreakdown] = Field(default_factory=list)
    product_subtotal_minor: int = 0
    additional_costs_minor: int | None = None
    estimated_total_minor: int | None = None
    total_excess_units_by_dim: dict[str, str] = Field(default_factory=dict)
    missing_products: list[MissingProductInfo] = Field(default_factory=list)
    conditional_offer_count: int = 0
    unknown_cost_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    savings_vs_baseline: SavingsResult | None = None
    explanation: str


class PbsBenchmarkItem(BaseModel):
    product_id: str
    required_quantity: Decimal
    normalized_unit: str
    pbs_avg_unit_price: Decimal
    estimated_reference_cost_minor: int
    observation_date: date
    source_reference: str | None = None


class PbsReferenceBasket(BaseModel):
    label: str = "Estimated PBS benchmark basket"
    disclaimer: str = (
        "Statistical market survey reference only — NOT a purchasable store or legal maximum."
    )
    city_id: str
    covered_line_count: int
    requested_line_count: int
    estimated_reference_total_minor: int | None = None
    items: list[PbsBenchmarkItem] = Field(default_factory=list)


class ProductOfferComparisonItem(BaseModel):
    observation_id: str
    store_name: str
    retailer_name: str
    original_product_name: str
    brand_name: str | None = None
    source_type: str
    location_scope: str
    availability_status: str
    observation_date: date
    package_quantity: Decimal
    package_unit: str
    package_price_minor: int
    normalized_unit: str
    normalized_unit_price: Decimal
    required_packages: int
    purchased_quantity: Decimal
    excess_quantity: Decimal
    total_required_cost_minor: int
    eligibility_status: EligibilityStatus
    offer_conditions: str | None = None
    source_reference: str | None = None


class ProductComparisonResponse(BaseModel):
    city_id: str
    product_id: str
    required_quantity: Decimal
    required_unit: str
    sort_by: str
    sort_explanation: str
    offers: list[ProductOfferComparisonItem]
    excluded_offers: list[OfferEligibilityResult] = Field(default_factory=list)
    pbs_reference_unit_price: Decimal | None = None


class BasketComparisonResponse(BaseModel):
    comparison_id: str
    created_at: datetime
    city_id: str
    data_freshness: str
    request_snapshot: BasketComparisonRequest
    price_observation_ids: list[str] = Field(default_factory=list)
    single_store: StrategyResult
    single_store_alternatives: list[StrategyResult] = Field(default_factory=list)
    multi_store: StrategyResult
    balanced: StrategyResult
    pbs_reference_basket: PbsReferenceBasket | None = None
    excluded_offer_summary: dict[str, int] = Field(default_factory=dict)
    recommended_strategy: Literal["single_store", "multi_store", "balanced"] | None = None


class ShoppingListStoreGroup(BaseModel):
    store_key: str
    store_name: str
    retailer_name: str
    location_note: str
    items: list[PackageAllocation]
    product_subtotal_minor: int
    additional_costs_minor: int | None = None
    estimated_store_total_minor: int | None = None
    unknown_cost_fields: list[str] = Field(default_factory=list)


class ShoppingListOut(BaseModel):
    comparison_id: str
    strategy: str
    city_id: str
    generated_at: datetime
    store_groups: list[ShoppingListStoreGroup]
    product_subtotal_minor: int
    additional_costs_minor: int | None = None
    estimated_total_minor: int | None = None
    missing_products: list[MissingProductInfo] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    copyable_text: str
