"""Phase 9 Google ADK assistant conversations, messages, tool traces, and pending approval actions.

Revision ID: b901_phase9_adk_assistant
Revises: b801_phase8_haqcheck
Create Date: 2026-12-01 13:53:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b901_phase9_adk_assistant"
down_revision = "b801_phase8_haqcheck"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assistant_conversations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("title", sa.String(200), nullable=False, server_default="New Household Session"),
        sa.Column("language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("adk_session_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active','archived')", name="ck_asst_conv_status"),
    )

    op.create_table(
        "assistant_messages",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(64),
            sa.ForeignKey("assistant_conversations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("structured_cards_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("source_references_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("model_used", sa.String(80), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("usage_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user','assistant','system')", name="ck_asst_msg_role"),
    )

    op.create_table(
        "assistant_tool_events",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(64),
            sa.ForeignKey("assistant_conversations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "message_id",
            sa.String(64),
            sa.ForeignKey("assistant_messages.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("tool_name", sa.String(80), nullable=False),
        sa.Column("execution_id", sa.String(64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("safe_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_references_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.CheckConstraint("status IN ('completed','failed','blocked')", name="ck_asst_tool_status"),
    )

    op.create_table(
        "assistant_pending_actions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "household_id",
            sa.String(64),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "conversation_id",
            sa.String(64),
            sa.ForeignKey("assistant_conversations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("action_type", sa.String(48), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("canonical_payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("plan_version_id", sa.String(64), nullable=True),
        sa.Column("household_state_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("single_use_token", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("execution_result_json", sa.Text(), nullable=False, server_default="{}"),
        sa.CheckConstraint(
            "action_type IN ('APPROVE_SHOPPING_PLAN','RECORD_RECEIPT_PURCHASE','RECORD_BUDGET_ADJUSTMENT')",
            name="ck_asst_action_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending','confirmed','cancelled','expired','failed')",
            name="ck_asst_action_status",
        ),
    )


def downgrade() -> None:
    op.drop_table("assistant_pending_actions")
    op.drop_table("assistant_tool_events")
    op.drop_table("assistant_messages")
    op.drop_table("assistant_conversations")
