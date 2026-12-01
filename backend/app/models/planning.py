"""Shopping plan versioning, confirmed purchases, and adaptive agent event ORM models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import new_uuid, utcnow


class ShoppingPlan(Base):
    __tablename__ = "shopping_plans"
    __table_args__ = (
        CheckConstraint(
            "plan_status IN ('draft','proposed','approved','superseded','completed','cancelled')",
            name="ck_shopping_plans_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    budget_cycle_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("budget_cycles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    active_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class BasketComparison(Base):
    """Immutable session-scoped snapshot of a Phase 6 MartCompare basket comparison."""

    __tablename__ = "basket_comparisons"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    city_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    request_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    price_snapshot_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    selected_strategy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    data_freshness: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ShoppingPlanVersion(Base):
    __tablename__ = "shopping_plan_versions"
    __table_args__ = (
        UniqueConstraint("shopping_plan_id", "version_number", name="uq_plan_version_num"),
        CheckConstraint(
            "approval_status IN ('draft','proposed','approved','superseded','rejected')",
            name="ck_plan_version_approval",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    shopping_plan_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("shopping_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_version_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("shopping_plan_versions.id", ondelete="SET NULL"), nullable=True
    )
    estimated_total_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_additional_cost_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_budget_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    protected_reserve_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shortfall_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    affordability_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    completeness_status: Mapped[str] = mapped_column(String(32), nullable=False, default="INSUFFICIENT_DATA")
    solver_status: Mapped[str] = mapped_column(String(32), nullable=False, default="INFEASIBLE")
    selected_strategy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    input_snapshot: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    source_snapshot: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    result_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    generation_reason: Mapped[str] = mapped_column(String(120), nullable=False, default="initial_draft")
    approval_status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ShoppingPlanItem(Base):
    __tablename__ = "shopping_plan_items"
    __table_args__ = (
        CheckConstraint("required_quantity > 0", name="ck_plan_item_req_pos"),
        CheckConstraint("purchase_quantity > 0", name="ck_plan_item_purch_pos"),
        CheckConstraint("package_count >= 1", name="ck_plan_item_pkg_count"),
        CheckConstraint("estimated_cost_minor >= 0", name="ck_plan_item_cost_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    plan_version_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("shopping_plan_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    grocery_requirement_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("grocery_requirements.id", ondelete="SET NULL"), nullable=True
    )
    canonical_product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="RESTRICT"), nullable=False
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    optional_store_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    price_observation_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("price_observations.id", ondelete="SET NULL"), nullable=True
    )
    required_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    purchase_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    package_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    estimated_cost_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    substitution_status: Mapped[str] = mapped_column(String(24), nullable=False, default="none")


class Purchase(Base):
    __tablename__ = "purchases"
    __table_args__ = (
        CheckConstraint("confirmed_total_minor >= 0", name="ck_purchases_total_nonneg"),
        CheckConstraint(
            "confirmation_status IN ('pending','confirmed','cancelled')",
            name="ck_purchases_status",
        ),
        UniqueConstraint("household_id", "idempotency_key", name="uq_purchases_household_idemp"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    budget_cycle_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("budget_cycles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    optional_receipt_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("receipts.id", ondelete="SET NULL"), nullable=True
    )
    optional_store_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    confirmed_total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    confirmation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="confirmed")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PurchaseItem(Base):
    __tablename__ = "purchase_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_purch_item_qty_pos"),
        CheckConstraint("actual_cost_minor >= 0", name="ck_purch_item_cost_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    purchase_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("purchases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_product_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("canonical_products.id", ondelete="SET NULL"), nullable=True
    )
    optional_product_variant_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    actual_cost_minor: Mapped[int] = mapped_column(Integer, nullable=False)


class HouseholdEvent(Base):
    __tablename__ = "household_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('BUDGET_CREATED','BUDGET_ADJUSTED','BUDGET_CYCLE_UPDATED','PURCHASE_CONFIRMED',"
            "'PANTRY_UPDATED','REQUIREMENT_UPDATED','PRICE_SNAPSHOT_IMPORTED',"
            "'PLAN_APPROVED','PLAN_REVIEW_REQUESTED',"
            "'RETAIL_PRICE_SNAPSHOT_IMPORTED','QUOTATION_CONFIRMED','QUOTATION_UPDATED','QUOTATION_EXPIRED',"
            "'RECEIPT_CONFIRMED','RECEIPT_AUDITED','RECEIPT_LINKED_TO_PURCHASE',"
            "'PLAN_IMPACT_DETECTED','PLAN_REVISION_PROPOSED','PLAN_REVISION_APPROVED',"
            "'PLAN_REVISION_REJECTED','PLAN_REVISION_SUPERSEDED')",
            name="ck_household_events_type",
        ),
        CheckConstraint(
            "event_status IN ('pending','processing','processed','failed_retryable','failed_terminal','ignored','failed')",
            name="ck_household_events_status",
        ),
        UniqueConstraint("household_id", "idempotency_key", name="uq_events_household_idemp"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_payload: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    event_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    claimed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_source: Mapped[str] = mapped_column(String(48), nullable=False, default="system")
    state_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlanRevisionRequest(Base):
    __tablename__ = "plan_revision_requests"
    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('pending','processing','proposed','completed','failed')",
            name="ck_plan_rev_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shopping_plan_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("shopping_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    triggering_event_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("household_events.id", ondelete="CASCADE"), nullable=False
    )
    revision_reason: Mapped[str] = mapped_column(String(255), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    proposed_version_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("shopping_plan_versions.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
