"""Genuine Google ADK Runner orchestration service with session binding, real traces, and resource guardrails."""

from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass
from typing import Any, Protocol

import google.adk as adk
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.agent_instruction import AGENT_INSTRUCTION_VERSION
from app.agents.root_agent import create_rashan360_root_agent
from app.agents.tool_registry import TOOL_GROUP_CATALOG
from app.config import Settings
from app.models.assistant import (
    AssistantConversation,
    AssistantMessage,
    AssistantToolEvent,
)
from app.models.base import utcnow
from app.services.ai.ai_error_handler import GeminiServiceError, classify_gemini_exception
from app.tools.context import ToolExecutionContext

ADK_APP_NAME = "rashan360_ai"


@dataclass(frozen=True)
class AgentTurnOutput:
    reply_text: str
    model_used: str
    latency_ms: int
    usage: dict[str, int] | None


class AgentExecutorProtocol(Protocol):
    """Dependency-injection interface allowing deterministic tests alongside genuine ADK runs."""

    async def execute_turn(
        self,
        *,
        ctx: ToolExecutionContext,
        conversation: AssistantConversation,
        user_message: str,
        history: list[dict[str, str]],
    ) -> AgentTurnOutput: ...


class GoogleADKRunnerExecutor:
    """Executes genuine Google ADK (`LlmAgent` + `Runner` + `InMemorySessionService`) turns."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session_service = InMemorySessionService()

    async def execute_turn(
        self,
        *,
        ctx: ToolExecutionContext,
        conversation: AssistantConversation,
        user_message: str,
        history: list[dict[str, str]],
    ) -> AgentTurnOutput:
        if not self._settings.adk_enabled:
            raise GeminiServiceError(
                "AI_DISABLED",
                "Google ADK assistant is disabled by server configuration. Deterministic Rashan Rescue, MartCompare, and HaqCheck tools remain fully available.",
                http_status=503,
            )
        if not self._settings.gemini_api_key or not self._settings.gemini_api_key.get_secret_value().strip():
            raise GeminiServiceError(
                "AI_NOT_CONFIGURED",
                "Gemini API key is not configured in backend/.env. Deterministic features remain fully available.",
                http_status=503,
            )

        # Ensure google-genai client inside ADK uses the backend-only GEMINI_API_KEY
        os.environ["GOOGLE_API_KEY"] = self._settings.gemini_api_key.get_secret_value()
        os.environ["GEMINI_API_KEY"] = self._settings.gemini_api_key.get_secret_value()

        model_id = (self._settings.adk_model or self._settings.gemini_model or "gemini-3.5-flash-lite").strip()
        agent = create_rashan360_root_agent(ctx, model=model_id)
        runner = Runner(
            agent=agent,
            app_name=ADK_APP_NAME,
            session_service=self._session_service,
        )

        # Create/ensure ADK runtime session bound to household_id + conversation.adk_session_id
        existing_session = await self._session_service.get_session(
            app_name=ADK_APP_NAME,
            user_id=ctx.household_id,
            session_id=conversation.adk_session_id,
        )
        if existing_session is None:
            await self._session_service.create_session(
                app_name=ADK_APP_NAME,
                user_id=ctx.household_id,
                session_id=conversation.adk_session_id,
            )

        # Include bounded recent conversation context only when starting a fresh in-memory ADK session
        prompt_text = user_message
        if existing_session is None and history:
            recent = history[-4:]
            lines = [f"{m['role'].upper()}: {m['content'][:400]}" for m in recent]
            prompt_text = (
                "Recent conversation context:\n"
                + "\n".join(lines)
                + f"\n\nCurrent user message:\n{user_message}"
            )

        content = types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)])

        t0 = time.perf_counter()
        final_parts: list[str] = []
        usage_totals: dict[str, int] = {}

        async def _consume() -> None:
            async for event in runner.run_async(
                user_id=ctx.household_id,
                session_id=conversation.adk_session_id,
                new_message=content,
            ):
                um = getattr(event, "usage_metadata", None)
                if um is not None:
                    for attr, key in (
                        ("prompt_token_count", "input_tokens"),
                        ("candidates_token_count", "output_tokens"),
                        ("total_token_count", "total_tokens"),
                    ):
                        val = getattr(um, attr, None)
                        if isinstance(val, int):
                            usage_totals[key] = usage_totals.get(key, 0) + val

                if event.is_final_response() and event.content and event.content.parts:
                    for part in event.content.parts:
                        text = getattr(part, "text", None)
                        if text:
                            final_parts.append(text)

        try:
            await asyncio.wait_for(
                _consume(),
                timeout=float(self._settings.adk_request_timeout_seconds),
            )
        except asyncio.TimeoutError as exc:
            raise GeminiServiceError(
                "AI_TIMEOUT",
                "The assistant request timed out. You can retry or use Rashan Rescue / MartCompare / HaqCheck directly.",
                http_status=504,
            ) from exc
        except Exception as exc:  # noqa: BLE001
            raise classify_gemini_exception(exc) from exc

        dt_ms = int((time.perf_counter() - t0) * 1000)
        reply = "\n".join(p.strip() for p in final_parts if p.strip()).strip()
        if not reply:
            reply = (
                "I completed the authorized backend tool checks, but could not compose a summary response. "
                "Please review the structured cards below or ask a follow-up question."
            )
        return AgentTurnOutput(
            reply_text=reply,
            model_used=model_id,
            latency_ms=dt_ms,
            usage=usage_totals or None,
        )


def get_assistant_status_payload(settings: Settings) -> dict[str, Any]:
    """Return non-sensitive ADK assistant configuration and capability metadata."""
    has_key = bool(settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip())
    enabled = bool(settings.adk_enabled)
    return {
        "enabled": enabled,
        "configured": has_key,
        "available": enabled and has_key,
        "adk_version": getattr(adk, "__version__", "unknown"),
        "agent_name": "rashan360_agent",
        "instruction_version": AGENT_INSTRUCTION_VERSION,
        "model": (settings.adk_model or settings.gemini_model or "gemini-3.5-flash-lite").strip(),
        "max_tool_calls": settings.adk_max_tool_calls,
        "max_turns": settings.adk_max_turns,
        "timeout_seconds": settings.adk_request_timeout_seconds,
        "tool_groups": TOOL_GROUP_CATALOG,
        "deterministic_fallback_available": True,
    }


async def run_conversation_turn(
    db: Session,
    *,
    settings: Settings,
    household_id: str,
    conversation: AssistantConversation,
    user_message: str,
    executor: AgentExecutorProtocol | None = None,
) -> dict[str, Any]:
    """Persist user message, run ADK turn, persist genuine tool trace & assistant reply."""
    # Save user message first
    user_msg = AssistantMessage(
        conversation_id=conversation.id,
        household_id=household_id,
        role="user",
        content=user_message,
    )
    db.add(user_msg)
    conversation.message_count += 1
    if conversation.title == "New Household Session":
        conversation.title = user_message[:60].strip() or "Household Session"
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(user_msg)

    # Load bounded recent history (excluding just-inserted message)
    prior_rows = db.scalars(
        select(AssistantMessage)
        .where(
            AssistantMessage.conversation_id == conversation.id,
            AssistantMessage.id != user_msg.id,
        )
        .order_by(AssistantMessage.created_at.desc())
        .limit(8)
    ).all()
    history = [{"role": r.role, "content": r.content} for r in reversed(prior_rows)]

    ctx = ToolExecutionContext(
        db=db,
        household_id=household_id,
        conversation_id=conversation.id,
        max_tool_calls=settings.adk_max_tool_calls,
    )
    runner_exec = executor or GoogleADKRunnerExecutor(settings)
    turn = await runner_exec.execute_turn(
        ctx=ctx,
        conversation=conversation,
        user_message=user_message,
        history=history,
    )

    asst_msg = AssistantMessage(
        conversation_id=conversation.id,
        household_id=household_id,
        role="assistant",
        content=turn.reply_text,
        structured_cards_json=json.dumps(ctx.structured_cards),
        source_references_json=json.dumps(ctx.source_references),
        model_used=turn.model_used,
        latency_ms=turn.latency_ms,
        usage_json=json.dumps(turn.usage or {}),
    )
    db.add(asst_msg)
    db.flush()

    for tr in ctx.traces:
        db.add(
            AssistantToolEvent(
                conversation_id=conversation.id,
                message_id=asst_msg.id,
                household_id=household_id,
                tool_name=tr.tool_name,
                execution_id=tr.execution_id,
                started_at=tr.started_at,
                completed_at=tr.completed_at,
                duration_ms=tr.duration_ms,
                status=tr.status,
                safe_summary=tr.safe_summary,
                source_references_json=json.dumps(tr.source_references),
                error_code=tr.error_code,
            )
        )

    conversation.message_count += 1
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(asst_msg)

    return {
        "conversation_id": conversation.id,
        "user_message_id": user_msg.id,
        "assistant_message": {
            "id": asst_msg.id,
            "role": asst_msg.role,
            "content": asst_msg.content,
            "structured_cards": ctx.structured_cards,
            "source_references": ctx.source_references,
            "model_used": turn.model_used,
            "latency_ms": turn.latency_ms,
            "usage": turn.usage or {},
            "created_at": asst_msg.created_at.isoformat(),
        },
        "tool_events": [tr.to_dict() for tr in ctx.traces],
        "pending_actions": ctx.pending_actions_created,
    }
