"""Phase 9 Google ADK assistant conversations, messages, tool execution traces, and pending approval actions."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import new_uuid, utcnow


class AssistantConversation(Base):
    __tablename__ = "assistant_conversations"
    __table_args__ = (
        CheckConstraint("status IN ('active','archived')", name="ck_asst_conv_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New Household Session")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    adk_session_id: Mapped[str] = mapped_column(String(128), nullable=False, default=new_uuid)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user','assistant','system')", name="ck_asst_msg_role"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assistant_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_cards_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    source_references_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    model_used: Mapped[str | None] = mapped_column(String(80), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usage_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AssistantToolEvent(Base):
    __tablename__ = "assistant_tool_events"
    __table_args__ = (
        CheckConstraint("status IN ('completed','failed','blocked')", name="ck_asst_tool_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assistant_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("assistant_messages.id", ondelete="CASCADE"), nullable=True, index=True
    )
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False)
    execution_id: Mapped[str] = mapped_column(String(64), nullable=False, default=new_uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    safe_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_references_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AssistantPendingAction(Base):
    __tablename__ = "assistant_pending_actions"
    __table_args__ = (
        CheckConstraint(
            "action_type IN ('APPROVE_SHOPPING_PLAN','APPROVE_PLAN_REVISION','RECORD_RECEIPT_PURCHASE','RECORD_BUDGET_ADJUSTMENT')",
            name="ck_asst_action_type",
        ),
        CheckConstraint(
            "status IN ('pending','confirmed','cancelled','expired','failed')",
            name="ck_asst_action_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assistant_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    plan_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    household_state_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    single_use_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, default=new_uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_result_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
