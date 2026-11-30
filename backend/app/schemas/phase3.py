"""Pydantic v2 request and response schemas for Phase 3 APIs."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field


# --- Public catalog & reference schemas ---


class CityOut(BaseModel):
    id: str
    canonical_name: str
    name_urdu: str | None = None
    province: str
    country: str
    timezone: str
    pbs_city_code: str | None = None
    verification_status: str


class CategoryOut(BaseModel):
    id: str
    canonical_name: str
    name_urdu: str | None = None
    parent_category_id: str | None = None


class ProductAliasOut(BaseModel):
    alias: str
    language: str
    verification_status: str


class ProductOut(BaseModel):
    id: str
    category_id: str
    canonical_name: str
    name_urdu: str | None = None
    product_type: str
    specification: str | None = None
    grade: str | None = None
    base_unit: str
    verification_status: str
    aliases: list[ProductAliasOut] = Field(default_factory=list)


class DataSourceOut(BaseModel):
    id: str
    source_name: str
    source_type: str
    official_url: str | None = None
    access_method: str
    verification_status: str
    freshness_policy: str


class DataStatusOut(BaseModel):
    cities_count: int
    verified_pbs_cities_count: int = 0
    categories_count: int
    products_count: int
    mapped_commodities_count: int = 0
    aliases_count: int
    official_price_observations_count: int
    retailer_price_observations_count: int
    notified_rules_count: int = 0
    latest_observation_date: date | None = None
    freshness_status: str = "not_configured"
    official_feeds_status: str
    notified_feeds_status: str = "blocked_no_verified_public_source"
    retailer_feeds_status: str


class PriceObservationOut(BaseModel):
    id: str
    canonical_product_id: str
    city_id: str
    price_kind: str
    amount_minor: int
    amount_pkr: str
    currency: str
    original_package_quantity: str
    original_package_unit: str
    normalized_quantity: str
    normalized_unit: str
    normalized_unit_price: str
    observation_date: date
    availability_status: str
    verification_status: str
    is_demo: bool


# --- Utility endpoints ---


class NormalizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=300)


class NormalizeResponse(BaseModel):
    original_text: str
    normalized_text: str
    product_query: str
    extracted_quantity: str | None = None
    extracted_unit: str | None = None
    normalized_quantity: str | None = None
    normalized_unit: str | None = None
    package_count: int
    dimension: str | None = None


class MatchRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=300)
    barcode: str | None = Field(default=None, max_length=64)
    brand_name: str | None = Field(default=None, max_length=120)
    expected_unit: str | None = Field(default=None, max_length=24)


class MatchResponse(BaseModel):
    original_input: str
    normalized_input: str
    candidate_product_ids: list[str]
    matched_variant_id: str | None = None
    match_classification: str
    similarity_score: float | None = None
    matching_evidence: list[str]
    conflicting_attributes: list[str]
    missing_attributes: list[str]
    requires_confirmation: bool


class UnitConvertRequest(BaseModel):
    quantity: Decimal | str | None = None
    from_unit: str | None = Field(default=None, max_length=32)
    to_unit: str | None = Field(default=None, max_length=32)
    multipack_expression: str | None = Field(default=None, max_length=80)


class UnitConvertResponse(BaseModel):
    original_quantity: str
    original_unit: str
    normalized_quantity: str
    normalized_unit: str
    dimension: str
    package_count: int


# --- Household & Budget ---


class HouseholdUpdate(BaseModel):
    household_label: str | None = Field(default=None, min_length=1, max_length=120)
    city_id: str | None = Field(default=None, max_length=64)
    household_size: int | None = Field(default=None, ge=1, le=30)
    preferred_language: Literal["en", "ur"] | None = None
    maximum_stores: int | None = Field(default=None, ge=1, le=10)
    allow_substitutions: bool | None = None
    estimated_travel_cost_minor: int | None = Field(default=None, ge=0)
    estimated_delivery_cost_minor: int | None = Field(default=None, ge=0)
    shopping_frequency: str | None = Field(default=None, max_length=32)


class HouseholdOut(BaseModel):
    id: str
    household_label: str
    city_id: str | None = None
    household_size: int
    preferred_language: str
    preferred_currency: str
    maximum_stores: int
    allow_substitutions: bool
    estimated_travel_cost_minor: int | None = None
    estimated_delivery_cost_minor: int | None = None
    shopping_frequency: str


class BudgetCreate(BaseModel):
    cycle_start_date: date | None = None
    reset_date: date
    allocated_budget_minor: int = Field(..., ge=0, le=100_000_000)
    opening_spending_minor: int = Field(default=0, ge=0, le=100_000_000)


class BudgetAdjustmentCreate(BaseModel):
    adjustment_amount_minor: int = Field(..., ge=-50_000_000, le=50_000_000)
    adjustment_reason: str = Field(..., min_length=1, max_length=255)
    confirmation_status: Literal["pending", "confirmed"] = "confirmed"
    idempotency_key: str | None = Field(default=None, max_length=128)


class BudgetOut(BaseModel):
    id: str
    cycle_start_date: date
    reset_date: date
    allocated_budget_minor: int
    opening_spending_minor: int
    confirmed_adjustments_minor: int
    confirmed_purchases_minor: int
    remaining_budget_minor: int
    remaining_budget_pkr: str
    days_remaining: int
    daily_allowance_minor: int | None = None
    daily_allowance_pkr: str | None = None
    is_overspent: bool
    currency: str
    status: str


# --- Pantry & Requirements ---


class PantryCreate(BaseModel):
    original_product_name: str = Field(..., min_length=1, max_length=200)
    available_quantity: Decimal = Field(..., ge=0)
    unit: str = Field(..., min_length=1, max_length=24)
    optional_expiry_date: date | None = None
    notes: str | None = Field(default=None, max_length=400)


class PantryUpdate(BaseModel):
    original_product_name: str | None = Field(default=None, min_length=1, max_length=200)
    available_quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, min_length=1, max_length=24)
    optional_expiry_date: date | None = None
    notes: str | None = Field(default=None, max_length=400)


class PantryOut(BaseModel):
    id: str
    original_product_name: str
    canonical_product_id: str | None = None
    available_quantity: str
    unit: str
    normalized_quantity: str | None = None
    normalized_unit: str | None = None
    optional_expiry_date: date | None = None
    notes: str | None = None


class RequirementCreate(BaseModel):
    original_product_name: str = Field(..., min_length=1, max_length=200)
    required_quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    priority: Literal["essential", "optional"] = "optional"
    substitution_allowed: bool = True
    confirmation_status: Literal["pending", "confirmed"] = "confirmed"


class RequirementUpdate(BaseModel):
    original_product_name: str | None = Field(default=None, min_length=1, max_length=200)
    required_quantity: Decimal | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, min_length=1, max_length=24)
    priority: Literal["essential", "optional"] | None = None
    substitution_allowed: bool | None = None
    confirmation_status: Literal["pending", "confirmed"] | None = None


class RequirementOut(BaseModel):
    id: str
    original_product_name: str
    canonical_product_id: str | None = None
    required_quantity: str
    unit: str
    priority: str
    substitution_allowed: bool
    confirmation_status: str


# --- Quotations ---


class QuotationItemIn(BaseModel):
    original_product_name: str = Field(..., min_length=1, max_length=200)
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    quoted_price_minor: int = Field(..., ge=0, le=50_000_000)


class QuotationCreate(BaseModel):
    shop_label: str = Field(..., min_length=1, max_length=160)
    neighborhood: str | None = Field(default=None, max_length=160)
    city_id: str = Field(default="lahore", max_length=64)
    quotation_date: date
    validity_end: date | None = None
    source_type: Literal[
        "manual_entry", "shop_price_board", "handwritten_quotation", "whatsapp_quotation", "other"
    ] = "manual_entry"
    sharing_consent_status: Literal["private", "opted_in_anonymized"] = "private"
    items: list[QuotationItemIn] = Field(..., min_length=1, max_length=100)


class QuotationItemOut(BaseModel):
    id: str
    original_product_name: str
    canonical_product_id: str | None = None
    quantity: str
    unit: str
    quoted_price_minor: int
    quoted_price_pkr: str
    normalized_unit_price: str | None = None
    match_classification: str
    confirmation_status: str


class QuotationOut(BaseModel):
    id: str
    shop_label: str
    city_id: str
    quotation_date: date
    validity_end: date | None = None
    source_type: str
    review_status: str
    sharing_consent_status: str
    items: list[QuotationItemOut]


# --- Receipts ---


class ReceiptItemIn(BaseModel):
    original_product_name: str = Field(..., min_length=1, max_length=200)
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    unit_price_minor: int = Field(..., ge=0)
    line_total_minor: int = Field(..., ge=0)
    discount_minor: int = Field(default=0, ge=0)
    tax_minor: int = Field(default=0, ge=0)


class ReceiptCreate(BaseModel):
    store_label: str = Field(..., min_length=1, max_length=160)
    city_id: str = Field(default="lahore", max_length=64)
    receipt_date: date
    grand_total_minor: int = Field(..., ge=0)
    items: list[ReceiptItemIn] = Field(..., min_length=1, max_length=200)


class ReceiptItemOut(BaseModel):
    id: str
    original_product_name: str
    quantity: str
    unit: str
    unit_price_minor: int
    line_total_minor: int
    discount_minor: int
    tax_minor: int
    match_classification: str


class ReceiptOut(BaseModel):
    id: str
    store_label: str
    city_id: str
    receipt_date: date
    currency: str
    subtotal_minor: int
    discount_total_minor: int
    tax_total_minor: int
    grand_total_minor: int
    computed_grand_total_minor: int
    discrepancy_minor: int
    extraction_status: str
    confirmation_status: str
    items: list[ReceiptItemOut]


# --- Purchases, Plans & Events ---


class PurchaseItemIn(BaseModel):
    canonical_product_id: str | None = None
    quantity: Decimal = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    actual_cost_minor: int = Field(..., ge=0)


class PurchaseCreate(BaseModel):
    optional_receipt_id: str | None = None
    purchase_date: date | None = None
    confirmed_total_minor: int = Field(..., ge=0, le=100_000_000)
    idempotency_key: str = Field(..., min_length=1, max_length=128)
    items: list[PurchaseItemIn] = Field(default_factory=list)


class PurchaseOut(BaseModel):
    id: str
    budget_cycle_id: str
    optional_receipt_id: str | None = None
    purchase_date: date
    confirmed_total_minor: int
    confirmed_total_pkr: str
    confirmation_status: str
    idempotency_key: str
    duplicate_prevented: bool = False


class PlanOut(BaseModel):
    id: str
    budget_cycle_id: str
    plan_status: str
    active_version_id: str | None = None
    versions_count: int = 0


class HouseholdEventOut(BaseModel):
    id: str
    event_type: str
    entity_type: str
    entity_id: str
    event_payload: dict[str, Any]
    event_status: str
    created_at: datetime
