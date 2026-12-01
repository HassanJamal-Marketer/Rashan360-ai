"""Phase 10 Event-Driven Adaptive Household Replanning schema.

Revision ID: b1001_phase10_adaptive
Revises: b901_phase9_adk_assistant
Create Date: 2026-12-01 14:40:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b1001_phase10_adaptive"
down_revision = "b901_phase9_adk_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend household_events with durable outbox columns & Phase 10 event types/statuses
    with op.batch_alter_table("household_events") as batch_op:
        batch_op.add_column(sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"))
        batch_op.add_column(sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("claimed_by", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("correlation_id", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("event_source", sa.String(48), nullable=False, server_default="system"))
        batch_op.add_column(sa.Column("state_version", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("processing_note", sa.Text(), nullable=True))
        batch_op.drop_constraint("ck_household_events_type", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_type",
            "event_type IN ('BUDGET_CREATED','BUDGET_ADJUSTED','BUDGET_CYCLE_UPDATED','PURCHASE_CONFIRMED',"
            "'PANTRY_UPDATED','REQUIREMENT_UPDATED','PRICE_SNAPSHOT_IMPORTED',"
            "'PLAN_APPROVED','PLAN_REVIEW_REQUESTED',"
            "'RETAIL_PRICE_SNAPSHOT_IMPORTED','QUOTATION_CONFIRMED','QUOTATION_UPDATED','QUOTATION_EXPIRED',"
            "'RECEIPT_CONFIRMED','RECEIPT_AUDITED','RECEIPT_LINKED_TO_PURCHASE',"
            "'PLAN_IMPACT_DETECTED','PLAN_REVISION_PROPOSED','PLAN_REVISION_APPROVED',"
            "'PLAN_REVISION_REJECTED','PLAN_REVISION_SUPERSEDED')",
        )
        batch_op.drop_constraint("ck_household_events_status", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_status",
            "event_status IN ('pending','processing','processed','failed_retryable','failed_terminal','ignored','failed')",
        )

    # 2. Extend assistant_pending_actions check constraint for APPROVE_PLAN_REVISION
    with op.batch_alter_table("assistant_pending_actions") as batch_op:
        batch_op.drop_constraint("ck_asst_action_type", type_="check")
        batch_op.create_check_constraint(
            "ck_asst_action_type",
            "action_type IN ('APPROVE_SHOPPING_PLAN','APPROVE_PLAN_REVISION','RECORD_RECEIPT_PURCHASE','RECORD_BUDGET_ADJUSTMENT')",
        )

    # 3. Create adaptive_plan_revisions
    op.create_table(
        "adaptive_plan_revisions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "original_plan_id",
            sa.String(64),
            sa.ForeignKey("shopping_plans.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "original_plan_version_id",
            sa.String(64),
            sa.ForeignKey("shopping_plan_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "proposed_plan_version_id",
            sa.String(64),
            sa.ForeignKey("shopping_plan_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("triggering_event_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("household_state_hash", sa.String(64), nullable=False, index=True),
        sa.Column("dedup_fingerprint", sa.String(128), nullable=False, index=True),
        sa.Column("plan_evaluation_status", sa.String(32), nullable=False, server_default="REVIEW_RECOMMENDED"),
        sa.Column("revision_status", sa.String(24), nullable=False, server_default="PROPOSED"),
        sa.Column("impact_analysis_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("plan_diff_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("financial_comparison_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("revised_plan_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("explanation_text", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "explanation_source",
            sa.String(32),
            nullable=False,
            server_default="deterministic_template",
        ),
        sa.Column("pending_action_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "revision_status IN ('PENDING_ANALYSIS','ANALYZING','PROPOSED','AWAITING_APPROVAL',"
            "'APPROVED','REJECTED','SUPERSEDED','EXPIRED','FAILED')",
            name="ck_adaptive_rev_status",
        ),
        sa.CheckConstraint(
            "plan_evaluation_status IN ('STILL_FEASIBLE','REVIEW_RECOMMENDED','BUDGET_SHORTFALL',"
            "'OFFER_UNAVAILABLE','INSUFFICIENT_PRICE_DATA','REQUIREMENTS_CHANGED','PLAN_EXPIRED','NO_ACTIVE_PLAN')",
            name="ck_adaptive_eval_status",
        ),
    )

    # 4. Create household_notifications
    op.create_table(
        "household_notifications",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "event_id",
            sa.String(64),
            sa.ForeignKey("household_events.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "revision_id",
            sa.String(64),
            sa.ForeignKey("adaptive_plan_revisions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notification_type", sa.String(48), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False, server_default="info"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="unread", index=True),
        sa.Column("dedup_key", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('unread','read','dismissed','resolved')",
            name="ck_hh_notif_status",
        ),
        sa.CheckConstraint(
            "severity IN ('info','warning','action_required')",
            name="ck_hh_notif_severity",
        ),
        sa.UniqueConstraint("household_id", "dedup_key", name="uq_hh_notif_dedup"),
    )


def downgrade() -> None:
    op.drop_table("household_notifications")
    op.drop_table("adaptive_plan_revisions")
    with op.batch_alter_table("assistant_pending_actions") as batch_op:
        batch_op.drop_constraint("ck_asst_action_type", type_="check")
        batch_op.create_check_constraint(
            "ck_asst_action_type",
            "action_type IN ('APPROVE_SHOPPING_PLAN','RECORD_RECEIPT_PURCHASE','RECORD_BUDGET_ADJUSTMENT')",
        )
    with op.batch_alter_table("household_events") as batch_op:
        batch_op.drop_constraint("ck_household_events_status", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_status",
            "event_status IN ('pending','processed','ignored','failed')",
        )
        batch_op.drop_constraint("ck_household_events_type", type_="check")
        batch_op.create_check_constraint(
            "ck_household_events_type",
            "event_type IN ('BUDGET_CREATED','BUDGET_ADJUSTED','PURCHASE_CONFIRMED',"
            "'PANTRY_UPDATED','REQUIREMENT_UPDATED','PRICE_SNAPSHOT_IMPORTED',"
            "'PLAN_APPROVED','PLAN_REVIEW_REQUESTED',"
            "'RETAIL_PRICE_SNAPSHOT_IMPORTED','QUOTATION_CONFIRMED','QUOTATION_UPDATED','QUOTATION_EXPIRED',"
            "'RECEIPT_CONFIRMED','RECEIPT_AUDITED','RECEIPT_LINKED_TO_PURCHASE')",
        )
        for col in (
            "processing_note",
            "state_version",
            "event_source",
            "correlation_id",
            "claimed_by",
            "claimed_at",
            "max_retries",
            "retry_count",
        ):
            batch_op.drop_column(col)
