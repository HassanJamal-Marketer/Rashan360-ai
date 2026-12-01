"""Typed Pydantic models for Phase 7 Rashan Rescue Household Budget Optimization."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.optimization.models import (
    MissingProductInfo,
    PbsReferenceBasket,
    ShoppingMethod,
    SolverStatus,
    StoreCostAssumption,
    StrategyResult,
)

RequirementPriority = Literal["ESSENTIAL", "IMPORTANT", "OPTIONAL"]
ReserveMode = Literal["none", "fixed_pkr", "percentage"]
AffordabilityStatus = Literal["AFFORDABLE", "UNAFFORDABLE", "CONDITIONAL", "UNKNOWN"]
CompletenessStatus = Literal[
    "COMPLETE_TARGETS",
    "COMPLETE_ESSENTIAL_MINIMUMS",
    "PARTIAL_ESSENTIALS",
    "INSUFFICIENT_DATA",
]


class ReserveConfig(BaseModel):
    mode: ReserveMode = "none"
    fixed_minor: int = Field(default=0, ge=0, le=100_000_000)
    percentage: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    # Base for percentage reserve: remaining_budget (default) or allocated_budget
    percentage_base: Literal["remaining_budget", "allocated_budget"] = "remaining_budget"


class BudgetInput(BaseModel):
    allocated_budget_minor: int = Field(..., ge=0, le=100_000_000)
    opening_spending_minor: int = Field(default=0, ge=0, le=100_000_000)
    confirmed_adjustments_minor: int = Field(default=0, ge=-50_000_000, le=50_000_000)
    confirmed_purchases_minor: int = Field(default=0, ge=0, le=100_000_000)
    cycle_start_date: date | None = None
    reset_date: date | None = None
    custom_planning_days: int | None = Field(default=None, ge=1, le=365)
    reserve: ReserveConfig = Field(default_factory=ReserveConfig)


class BudgetSnapshot(BaseModel):
    allocated_budget_minor: int
    opening_spending_minor: int
    confirmed_adjustments_minor: int
    confirmed_purchases_minor: int
    remaining_budget_minor: int
    remaining_budget_pkr: str
    protected_reserve_minor: int
    protected_reserve_pkr: str
    available_planning_minor: int
    available_planning_pkr: str
    max_affordable_new_spending_minor: int
    days_remaining: int
    daily_allowance_minor: int | None = None
    daily_allowance_pkr: str | None = None
    daily_spendable_minor: int | None = None
    daily_spendable_pkr: str | None = None
    is_overspent: bool
    reset_date: date | None = None
    warnings: list[str] = Field(default_factory=list)


class PantryItemInput(BaseModel):
    pantry_id: str | None = None
    product_id: str = Field(..., min_length=1, max_length=64)
    available_quantity: Decimal = Field(..., ge=0)
    reserved_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    unit: str = Field(..., min_length=1, max_length=24)
    expiry_date: date | None = None
    usability_confirmed: bool = True


class RescueRequirementInput(BaseModel):
    requirement_id: str | None = None
    product_id: str = Field(..., min_length=1, max_length=64)
    target_quantity: Decimal = Field(..., gt=0)
    min_quantity: Decimal | None = Field(default=None, gt=0)
    unit: str = Field(..., min_length=1, max_length=24)
    priority: RequirementPriority = "ESSENTIAL"
    priority_order: int = Field(default=0, ge=0)
    preferred_brand: str | None = Field(default=None, max_length=120)
    required_specification: str | None = Field(default=None, max_length=160)
    allow_substitution: bool = False


class NetRequirementItem(BaseModel):
    product_id: str
    priority: RequirementPriority
    priority_order: int
    target_quantity_normalized: Decimal
    min_quantity_normalized: Decimal
    pantry_allocated_normalized: Decimal
    net_target_quantity: Decimal
    net_min_quantity: Decimal
    normalized_unit: str
    preferred_brand: str | None = None
    allow_substitution: bool = False
    pantry_notes: list[str] = Field(default_factory=list)


class CashFlowProjection(BaseModel):
    actual_remaining_budget_minor: int
    actual_remaining_budget_pkr: str
    protected_reserve_minor: int
    protected_reserve_pkr: str
    available_planning_budget_minor: int
    available_planning_budget_pkr: str
    proposed_shopping_cost_minor: int | None = None
    proposed_shopping_cost_pkr: str | None = None
    projected_remaining_budget_minor: int | None = None
    projected_remaining_budget_pkr: str | None = None
    projected_unallocated_balance_minor: int | None = None
    projected_unallocated_balance_pkr: str | None = None
    note: str = "Proposed spending does not deduct from actual remaining budget until purchases are confirmed."


class ShortfallAnalysis(BaseModel):
    has_shortfall: bool
    shortfall_type: Literal["NONE", "BUDGET_SHORTFALL", "MISSING_OFFERS", "UNKNOWN_COSTS", "MIXED"]
    minimum_essential_cost_minor: int | None = None
    available_planning_minor: int
    estimated_shortfall_minor: int
    estimated_shortfall_pkr: str
    hypothetical_reserve_release_available_minor: int
    shortfall_after_reserve_release_minor: int
    shortfall_after_reserve_release_pkr: str
    is_exact_minimum: bool = True
    causes: list[str] = Field(default_factory=list)
    explanation: str


class AlternativeScenario(BaseModel):
    scenario_id: str
    title: str
    description: str
    estimated_total_minor: int | None = None
    estimated_total_pkr: str | None = None
    budget_difference_minor: int | None = None
    essential_coverage_pct: Decimal
    target_coverage_pct: Decimal
    deferred_products: list[str] = Field(default_factory=list)
    selected_stores: list[str] = Field(default_factory=list)
    uses_reserve_release: bool = False
    uses_substitutions: bool = False
    requires_explicit_approval: bool = True
    required_approvals: list[str] = Field(default_factory=list)
    strategy_result: StrategyResult | None = None


class RescueOptimizeRequest(BaseModel):
    city_id: str = Field(..., min_length=1, max_length=64)
    household_size: int = Field(default=4, ge=1, le=30)
    budget: BudgetInput
    pantry: list[PantryItemInput] = Field(default_factory=list)
    requirements: list[RescueRequirementInput] = Field(..., min_length=1, max_length=40)
    maximum_stores: int = Field(default=2, ge=1, le=5)
    shopping_method: ShoppingMethod = "IN_STORE"
    convenience_tolerance_minor: int = Field(default=10_000, ge=0, le=5_000_000)
    excluded_stores: list[str] = Field(default_factory=list)
    store_cost_assumptions: list[StoreCostAssumption] = Field(default_factory=list)
    default_travel_cost_minor: int | None = Field(default=None, ge=0)
    default_delivery_fee_minor: int | None = Field(default=None, ge=0)
    allow_unknown_stock: bool = True
    allow_conditional_offers: bool = False
    max_data_age_days: int = Field(default=14, ge=1, le=365)


class RescuePlanResponse(BaseModel):
    plan_id: str
    plan_version_id: str
    version_number: int
    plan_status: str
    approval_status: str
    needs_review: bool = False
    created_at: datetime
    city_id: str
    budget_snapshot: BudgetSnapshot
    net_requirements: list[NetRequirementItem]
    pantry_warnings: list[str] = Field(default_factory=list)
    affordability_status: AffordabilityStatus
    completeness_status: CompletenessStatus
    solver_status: SolverStatus
    essential_coverage_pct: Decimal
    target_coverage_pct: Decimal
    selected_strategy: str | None = None
    recommended_basket: StrategyResult | None = None
    deferred_requirements: list[str] = Field(default_factory=list)
    missing_products: list[MissingProductInfo] = Field(default_factory=list)
    cash_flow: CashFlowProjection
    shortfall: ShortfallAnalysis
    scenarios: list[AlternativeScenario] = Field(default_factory=list)
    pbs_reference_basket: PbsReferenceBasket | None = None
    price_observation_ids: list[str] = Field(default_factory=list)
    explanation: str
