"""Phase 9 Google ADK Assistant API endpoints.

Security:
- Strictly session-scoped via get_current_household (never trusts caller household_id).
- CSRF enforced automatically by middleware on all POST/DELETE endpoints.
- Never exposes raw ADK session IDs, API keys, or hidden reasoning.
- Enforces input length bounds and per-session rate limiting.
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.agent_runner import (
    AgentExecutorProtocol,
    get_assistant_status_payload,
    run_conversation_turn,
)
from app.agents.confirmation_service import (
    cancel_pending_action,
    confirm_pending_action,
    list_pending_actions,
)
from app.config import Settings
from app.models.assistant import (
    AssistantConversation,
    AssistantMessage,
    AssistantToolEvent,
)
from app.models.household import Household
from app.security.session import get_current_household, get_db
from app.services.ai.ai_error_handler import GeminiServiceError

router = APIRouter(prefix="/assistant", tags=["assistant"])


class _AssistantRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, household_id: str, limit_per_min: int) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._buckets.setdefault(household_id, deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit_per_min:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Assistant message rate limit reached for this session. Please wait a minute or use Rashan Rescue / MartCompare directly.",
                )
            q.append(now)


_rate_limiter = _AssistantRateLimiter()


class ConversationCreateIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    language: Literal["en", "ur", "roman_ur"] = "en"


class MessageCreateIn(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


class ActionConfirmIn(BaseModel):
    expected_payload: dict[str, Any] | None = None


def _serialize_conversation(conv: AssistantConversation) -> dict[str, Any]:
    # Note: adk_session_id is intentionally NEVER exposed to clients
    return {
        "id": conv.id,
        "title": conv.title,
        "language": conv.language,
        "status": conv.status,
        "message_count": conv.message_count,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
    }


def _get_executor(request: Request) -> AgentExecutorProtocol | None:
    return getattr(request.app.state, "adk_agent_executor", None)


@router.get("/status")
def get_assistant_status(request: Request) -> dict[str, Any]:
    """Return non-sensitive ADK agent configuration, version, model, and tool catalog."""
    settings: Settings = request.app.state.settings
    return get_assistant_status_payload(settings)


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreateIn,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a new private household assistant conversation."""
    conv = AssistantConversation(
        household_id=household.id,
        title=(payload.title or "New Household Session").strip() or "New Household Session",
        language=payload.language,
        status="active",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv)


@router.get("/conversations")
def list_conversations(
    limit: int = Query(default=25, ge=1, le=100),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List the authenticated household's conversations."""
    rows = db.scalars(
        select(AssistantConversation)
        .where(AssistantConversation.household_id == household.id)
        .order_by(AssistantConversation.updated_at.desc())
        .limit(limit)
    ).all()
    return [_serialize_conversation(r) for r in rows]


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return a conversation with its messages, genuine tool events, and pending actions."""
    conv = db.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.household_id == household.id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    messages = db.scalars(
        select(AssistantMessage)
        .where(
            AssistantMessage.conversation_id == conv.id,
            AssistantMessage.household_id == household.id,
        )
        .order_by(AssistantMessage.created_at.asc())
    ).all()

    events = db.scalars(
        select(AssistantToolEvent)
        .where(
            AssistantToolEvent.conversation_id == conv.id,
            AssistantToolEvent.household_id == household.id,
        )
        .order_by(AssistantToolEvent.started_at.asc())
    ).all()

    pending = list_pending_actions(db, household_id=household.id, conversation_id=conv.id)

    return {
        "conversation": _serialize_conversation(conv),
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "structured_cards": json.loads(m.structured_cards_json or "[]"),
                "source_references": json.loads(m.source_references_json or "[]"),
                "model_used": m.model_used,
                "latency_ms": m.latency_ms,
                "usage": json.loads(m.usage_json or "{}"),
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
        "tool_events": [
            {
                "id": e.id,
                "message_id": e.message_id,
                "tool_name": e.tool_name,
                "execution_id": e.execution_id,
                "started_at": e.started_at.isoformat(),
                "completed_at": e.completed_at.isoformat(),
                "duration_ms": e.duration_ms,
                "status": e.status,
                "safe_summary": e.safe_summary,
                "source_references": json.loads(e.source_references_json or "[]"),
                "error_code": e.error_code,
            }
            for e in events
        ],
        "pending_actions": pending,
    }


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_conversation(
    conversation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a private household conversation and all cascaded messages/events/pending actions."""
    conv = db.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.household_id == household.id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    payload: MessageCreateIn,
    request: Request,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Send a message to rashan360_agent and return the grounded reply, real tool trace, and any pending approvals."""
    settings: Settings = request.app.state.settings
    if len(payload.content.strip()) == 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Message cannot be empty.")
    if len(payload.content) > settings.adk_max_input_chars:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Message exceeds maximum length of {settings.adk_max_input_chars} characters.",
        )

    _rate_limiter.check(household.id, settings.ai_rate_limit_per_minute)

    conv = db.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.household_id == household.id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    try:
        return await run_conversation_turn(
            db,
            settings=settings,
            household_id=household.id,
            conversation=conv,
            user_message=payload.content.strip(),
            executor=_get_executor(request),
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc


@router.get("/conversations/{conversation_id}/events")
def list_conversation_events(
    conversation_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return genuine ADK tool execution events for a household conversation."""
    conv = db.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.household_id == household.id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    events = db.scalars(
        select(AssistantToolEvent)
        .where(
            AssistantToolEvent.conversation_id == conv.id,
            AssistantToolEvent.household_id == household.id,
        )
        .order_by(AssistantToolEvent.started_at.asc())
    ).all()
    return [
        {
            "id": e.id,
            "message_id": e.message_id,
            "tool_name": e.tool_name,
            "execution_id": e.execution_id,
            "started_at": e.started_at.isoformat(),
            "completed_at": e.completed_at.isoformat(),
            "duration_ms": e.duration_ms,
            "status": e.status,
            "safe_summary": e.safe_summary,
            "source_references": json.loads(e.source_references_json or "[]"),
            "error_code": e.error_code,
        }
        for e in events
    ]


@router.post("/actions/{action_id}/confirm")
def confirm_action_endpoint(
    action_id: str,
    payload: ActionConfirmIn | None = None,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly confirm and execute a single-use server-stored pending action."""
    return confirm_pending_action(
        db,
        household_id=household.id,
        action_id=action_id,
        expected_payload=payload.expected_payload if payload else None,
    )


@router.post("/actions/{action_id}/cancel")
def cancel_action_endpoint(
    action_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cancel a pending approval action without executing any changes."""
    return cancel_pending_action(db, household_id=household.id, action_id=action_id)
