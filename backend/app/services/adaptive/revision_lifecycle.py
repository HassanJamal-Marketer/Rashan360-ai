"""Revision Approval Preparation, Rejection, and Stale Revision Lifecycle (Sections 22-24)."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.adaptive import AdaptivePlanRevision
from app.models.assistant import AssistantConversation, AssistantPendingAction
from app.models.base import utcnow
from app.services.adaptive.notification_service import resolve_notifications_for_revision
from app.services.adaptive.replanning_service import serialize_revision
from app.services.events import record_household_event
from app.tools.context import ToolExecutionContext


def prepare_revision_approval_action(
    db: Session,
    *,
    household_id: str,
    revision_id: str,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    """Create a server-controlled single-use AssistantPendingAction for approving a revision."""
    rev = db.scalar(
        select(AdaptivePlanRevision).where(
            AdaptivePlanRevision.id == revision_id,
            AdaptivePlanRevision.household_id == household_id,
        )
    )
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan revision not found.")

    if rev.revision_status not in {"PROPOSED", "AWAITING_APPROVAL"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Revision '{revision_id}' cannot be prepared for approval (status={rev.revision_status}).",
        )

    # Check household state freshness before preparing approval
    ctx = ToolExecutionContext(db=db, household_id=household_id, conversation_id=conversation_id or "adaptive")
    current_hash = ctx.compute_household_state_hash()
    if current_hash != rev.household_state_hash:
        rev.revision_status = "EXPIRED"
        rev.resolved_at = utcnow()
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This revision is stale because household state has changed. Please recalculate a fresh revision.",
        )

    # Ensure a valid conversation row exists for FK binding
    conv_id = conversation_id
    if not conv_id:
        conv = db.scalar(
            select(AssistantConversation)
            .where(AssistantConversation.household_id == household_id)
            .order_by(AssistantConversation.updated_at.desc())
            .limit(1)
        )
        if conv is None:
            conv = AssistantConversation(
                household_id=household_id,
                title="Adaptive Plan Reviews",
                language="en",
            )
            db.add(conv)
            db.flush()
        conv_id = conv.id

    fin = json.loads(rev.financial_comparison_json or "{}")
    canonical_payload = {
        "revision_id": rev.id,
        "original_plan_id": rev.original_plan_id,
        "original_plan_version_id": rev.original_plan_version_id,
        "proposed_plan_version_id": rev.proposed_plan_version_id,
        "revised_remaining_cost_minor": fin.get("revised_remaining_cost_minor", 0),
    }

    now = utcnow()
    action = AssistantPendingAction(
        household_id=household_id,
        conversation_id=conv_id,
        action_type="APPROVE_PLAN_REVISION",
        title=f"Approve Revised Shopping Plan ({rev.plan_evaluation_status})",
        summary=rev.explanation_text or "Approve the proposed revised shopping plan. Approving does NOT deduct actual spending.",
        canonical_payload_json=json.dumps(canonical_payload, sort_keys=True),
        plan_version_id=rev.proposed_plan_version_id,
        household_state_hash=rev.household_state_hash,
        status="pending",
        created_at=now,
        expires_at=now + timedelta(minutes=15),
    )
    db.add(action)
    db.flush()

    rev.pending_action_id = action.id
    rev.revision_status = "AWAITING_APPROVAL"
    db.commit()
    db.refresh(action)

    return {
        "action_id": action.id,
        "revision_id": rev.id,
        "action_type": action.action_type,
        "title": action.title,
        "summary": action.summary,
        "canonical_payload": canonical_payload,
        "status": action.status,
        "expires_at": action.expires_at.isoformat(),
        "requires_explicit_user_confirmation": True,
    }


def reject_plan_revision(
    db: Session,
    *,
    household_id: str,
    revision_id: str,
) -> dict[str, Any]:
    """Reject a proposed revision while preserving the original approved plan untouched."""
    rev = db.scalar(
        select(AdaptivePlanRevision).where(
            AdaptivePlanRevision.id == revision_id,
            AdaptivePlanRevision.household_id == household_id,
        )
    )
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan revision not found.")
    if rev.revision_status not in {"PROPOSED", "AWAITING_APPROVAL"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Revision '{revision_id}' is already resolved ({rev.revision_status}).",
        )

    now = utcnow()
    rev.revision_status = "REJECTED"
    rev.resolved_at = now
    if rev.pending_action_id:
        act = db.get(AssistantPendingAction, rev.pending_action_id)
        if act and act.status == "pending":
            act.status = "cancelled"
            act.resolved_at = now

    resolve_notifications_for_revision(db, household_id=household_id, revision_id=rev.id)

    record_household_event(
        db,
        household_id=household_id,
        event_type="PLAN_REVISION_REJECTED",
        entity_type="adaptive_plan_revision",
        entity_id=rev.id,
        payload={"original_plan_id": rev.original_plan_id},
        idempotency_key=f"plan_rev_rejected:{rev.id}",
    )
    db.commit()
    db.refresh(rev)
    return serialize_revision(rev)
