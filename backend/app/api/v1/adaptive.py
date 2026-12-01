"""Phase 10 Event-Driven Adaptive Replanning and In-App Notification API endpoints.

Security:
- Strictly session-scoped via get_current_household.
- CSRF enforced automatically on all POST endpoints.
- No public endpoints for arbitrary event injection.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.adaptive import AdaptivePlanRevision, HouseholdNotification
from app.models.household import Household
from app.models.planning import HouseholdEvent
from app.security.session import get_current_household, get_db
from app.services.adaptive.event_processor import (
    process_pending_events_for_household,
    recover_stale_claims,
)
from app.services.adaptive.notification_service import (
    list_notifications,
    mark_notification_status,
)
from app.services.adaptive.replanning_service import (
    evaluate_and_replan_household,
    serialize_revision,
)
from app.services.adaptive.revision_lifecycle import (
    prepare_revision_approval_action,
    reject_plan_revision,
)

router = APIRouter(tags=["adaptive"])


@router.get("/adaptive/status")
def get_adaptive_status(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return genuine adaptive replanning status, pending reviews, and unread notification counts."""
    pending_events = int(
        db.scalar(
            select(func.count())
            .select_from(HouseholdEvent)
            .where(
                HouseholdEvent.household_id == household.id,
                HouseholdEvent.event_status.in_(("pending", "failed_retryable")),
            )
        )
        or 0
    )
    open_revs = db.scalars(
        select(AdaptivePlanRevision)
        .where(
            AdaptivePlanRevision.household_id == household.id,
            AdaptivePlanRevision.revision_status.in_(("PROPOSED", "AWAITING_APPROVAL")),
        )
        .order_by(AdaptivePlanRevision.created_at.desc())
        .limit(5)
    ).all()
    unread_notifs = int(
        db.scalar(
            select(func.count())
            .select_from(HouseholdNotification)
            .where(
                HouseholdNotification.household_id == household.id,
                HouseholdNotification.status == "unread",
            )
        )
        or 0
    )
    return {
        "processing_mode": "durable_sqlite_outbox_post_commit",
        "scheduled_background_monitoring": False,
        "pending_event_count": pending_events,
        "open_revision_count": len(open_revs),
        "unread_notification_count": unread_notifs,
        "latest_revision": serialize_revision(open_revs[0]) if open_revs else None,
    }


@router.get("/adaptive/events")
def list_adaptive_events(
    limit: int = Query(default=30, ge=1, le=100),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(HouseholdEvent)
        .where(HouseholdEvent.household_id == household.id)
        .order_by(HouseholdEvent.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": e.id,
            "event_type": e.event_type,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "event_status": e.event_status,
            "retry_count": e.retry_count,
            "processing_note": e.processing_note,
            "created_at": e.created_at.isoformat(),
            "processed_at": e.processed_at.isoformat() if e.processed_at else None,
        }
        for e in rows
    ]


@router.get("/adaptive/reviews")
def list_pending_reviews(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(AdaptivePlanRevision)
        .where(
            AdaptivePlanRevision.household_id == household.id,
            AdaptivePlanRevision.revision_status.in_(("PROPOSED", "AWAITING_APPROVAL")),
        )
        .order_by(AdaptivePlanRevision.created_at.desc())
        .limit(20)
    ).all()
    return [serialize_revision(r) for r in rows]


@router.get("/adaptive/revisions")
def list_revisions(
    limit: int = Query(default=25, ge=1, le=100),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(AdaptivePlanRevision)
        .where(AdaptivePlanRevision.household_id == household.id)
        .order_by(AdaptivePlanRevision.created_at.desc())
        .limit(limit)
    ).all()
    return [serialize_revision(r) for r in rows]


@router.get("/adaptive/revisions/{revision_id}")
def get_revision_detail(
    revision_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rev = db.scalar(
        select(AdaptivePlanRevision).where(
            AdaptivePlanRevision.id == revision_id,
            AdaptivePlanRevision.household_id == household.id,
        )
    )
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan revision not found.")
    return serialize_revision(rev)


@router.get("/adaptive/revisions/{revision_id}/diff")
def get_revision_diff(
    revision_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rev = db.scalar(
        select(AdaptivePlanRevision).where(
            AdaptivePlanRevision.id == revision_id,
            AdaptivePlanRevision.household_id == household.id,
        )
    )
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan revision not found.")
    return {
        "revision_id": rev.id,
        "plan_evaluation_status": rev.plan_evaluation_status,
        "plan_diff": json.loads(rev.plan_diff_json or "[]"),
        "financial_comparison": json.loads(rev.financial_comparison_json or "{}"),
    }


@router.post("/adaptive/evaluate")
def evaluate_household_plan_endpoint(
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Process any pending household events and deterministically evaluate the active approved plan."""
    recover_stale_claims(db)
    processed = process_pending_events_for_household(db, household_id=household.id)
    eval_res = evaluate_and_replan_household(db, household_id=household.id)
    return {
        "processed_events": len(processed),
        **eval_res,
    }


@router.post("/adaptive/revisions/{revision_id}/recalculate")
def recalculate_revision_endpoint(
    revision_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rev = db.scalar(
        select(AdaptivePlanRevision).where(
            AdaptivePlanRevision.id == revision_id,
            AdaptivePlanRevision.household_id == household.id,
        )
    )
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan revision not found.")
    return evaluate_and_replan_household(
        db,
        household_id=household.id,
        triggering_event_ids=json.loads(rev.triggering_event_ids_json or "[]"),
        force_recalculate=True,
    )


@router.post("/adaptive/revisions/{revision_id}/prepare-approval", status_code=status.HTTP_201_CREATED)
def prepare_revision_approval_endpoint(
    revision_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return prepare_revision_approval_action(
        db,
        household_id=household.id,
        revision_id=revision_id,
    )


@router.post("/adaptive/revisions/{revision_id}/reject")
def reject_revision_endpoint(
    revision_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return reject_plan_revision(
        db,
        household_id=household.id,
        revision_id=revision_id,
    )


# --- Notifications ---


@router.get("/notifications")
def list_household_notifications(
    include_dismissed: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return list_notifications(
        db,
        household_id=household.id,
        include_dismissed=include_dismissed,
        limit=limit,
    )


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return mark_notification_status(
        db,
        household_id=household.id,
        notification_id=notification_id,
        new_status="read",
    )


@router.post("/notifications/{notification_id}/dismiss")
def dismiss_notification(
    notification_id: str,
    household: Household = Depends(get_current_household),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return mark_notification_status(
        db,
        household_id=household.id,
        notification_id=notification_id,
        new_status="dismissed",
    )
