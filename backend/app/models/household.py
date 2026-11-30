"""Household, anonymous session, budget cycle, and consent ORM models."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import new_uuid, utcnow


class HouseholdSession(Base):
    __tablename__ = "household_sessions"
    __table_args__ = (
        CheckConstraint(
            "session_status IN ('active','expired','revoked')",
            name="ck_household_sessions_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    session_status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class Household(Base):
    __tablename__ = "households"
    __table_args__ = (
        CheckConstraint("household_size >= 1", name="ck_households_size_min"),
        CheckConstraint("preferred_language IN ('en','ur')", name="ck_households_lang"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("household_sessions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    household_label: Mapped[str] = mapped_column(String(120), nullable=False, default="My Household")
    city_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    household_size: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    preferred_language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    preferred_currency: Mapped[str] = mapped_column(String(8), nullable=False, default="PKR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class HouseholdPreference(Base):
    __tablename__ = "household_preferences"
    __table_args__ = (
        CheckConstraint("maximum_stores >= 1", name="ck_household_prefs_max_stores"),
        CheckConstraint(
            "estimated_travel_cost_minor IS NULL OR estimated_travel_cost_minor >= 0",
            name="ck_household_prefs_travel_nonneg",
        ),
        CheckConstraint(
            "estimated_delivery_cost_minor IS NULL OR estimated_delivery_cost_minor >= 0",
            name="ck_household_prefs_delivery_nonneg",
        ),
    )

    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), primary_key=True
    )
    maximum_stores: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    preferred_retailer_types: Mapped[str] = mapped_column(Text, nullable=False, default='["supermarket","kiryana"]')
    allow_substitutions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    preferred_brands: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    estimated_travel_cost_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_delivery_cost_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shopping_frequency: Mapped[str] = mapped_column(String(32), nullable=False, default="weekly")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class BudgetCycle(Base):
    __tablename__ = "budget_cycles"
    __table_args__ = (
        CheckConstraint("allocated_budget_minor >= 0", name="ck_budget_cycles_alloc_nonneg"),
        CheckConstraint("opening_spending_minor >= 0", name="ck_budget_cycles_opening_nonneg"),
        CheckConstraint("status IN ('active','closed','archived')", name="ck_budget_cycles_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cycle_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    reset_date: Mapped[date] = mapped_column(Date, nullable=False)
    allocated_budget_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    opening_spending_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="PKR")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class BudgetAdjustment(Base):
    __tablename__ = "budget_adjustments"
    __table_args__ = (
        CheckConstraint(
            "confirmation_status IN ('pending','confirmed','rejected')",
            name="ck_budget_adjustments_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    budget_cycle_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("budget_cycles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    adjustment_amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    adjustment_reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    confirmation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="confirmed")


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    __table_args__ = (
        CheckConstraint(
            "consent_type IN ('data_sharing','receipt_processing','analytics')",
            name="ck_consent_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consent_type: Mapped[str] = mapped_column(String(48), nullable=False)
    consent_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
