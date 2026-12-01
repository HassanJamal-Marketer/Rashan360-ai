"""Phase 10 Event-Driven Adaptive Household Replanning ORM models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import new_uuid, utcnow


class AdaptivePlanRevision(Base):
    """Immutable-snapshot adaptive revision proposal referencing an approved shopping plan."""

    __tablename__ = "adaptive_plan_revisions"
    __table_args__ = (
        CheckConstraint(
            "revision_status IN ('PENDING_ANALYSIS','ANALYZING','PROPOSED','AWAITING_APPROVAL',"
            "'APPROVED','REJECTED','SUPERSEDED','EXPIRED','FAILED')",
            name="ck_adaptive_rev_status",
        ),
        CheckConstraint(
            "plan_evaluation_status IN ('STILL_FEASIBLE','REVIEW_RECOMMENDED','BUDGET_SHORTFALL',"
            "'OFFER_UNAVAILABLE','INSUFFICIENT_PRICE_DATA','REQUIREMENTS_CHANGED','PLAN_EXPIRED','NO_ACTIVE_PLAN')",
            name="ck_adaptive_eval_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_plan_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("shopping_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_plan_version_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("shopping_plan_versions.id", ondelete="CASCADE"), nullable=False
    )
    proposed_plan_version_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("shopping_plan_versions.id", ondelete="SET NULL"), nullable=True
    )
    triggering_event_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    household_state_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dedup_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    plan_evaluation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="REVIEW_RECOMMENDED")
    revision_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PROPOSED")
    impact_analysis_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    plan_diff_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    financial_comparison_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    revised_plan_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    explanation_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    explanation_source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="deterministic_template"
    )
    pending_action_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HouseholdNotification(Base):
    """Genuine in-app notification backed strictly by persisted household events."""

    __tablename__ = "household_notifications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('unread','read','dismissed','resolved')",
            name="ck_hh_notif_status",
        ),
        CheckConstraint(
            "severity IN ('info','warning','action_required')",
            name="ck_hh_notif_severity",
        ),
        UniqueConstraint("household_id", "dedup_key", name="uq_hh_notif_dedup"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("household_events.id", ondelete="SET NULL"), nullable=True
    )
    revision_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("adaptive_plan_revisions.id", ondelete="SET NULL"), nullable=True
    )
    notification_type: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="unread", index=True)
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
