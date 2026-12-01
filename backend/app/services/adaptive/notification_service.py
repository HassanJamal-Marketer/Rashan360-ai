"""Genuine in-app notification service backed strictly by persisted household events.

Deduplicates by (household_id, dedup_key) so repeated event deliveries never flood the user.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.adaptive import HouseholdNotification
from app.models.base import utcnow


def serialize_notification(n: HouseholdNotification) -> dict[str, Any]:
    return {
        "id": n.id,
        "event_id": n.event_id,
        "revision_id": n.revision_id,
        "notification_type": n.notification_type,
        "severity": n.severity,
        "title": n.title,
        "message": n.message,
        "status": n.status,
        "created_at": n.created_at.isoformat(),
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "resolved_at": n.resolved_at.isoformat() if n.resolved_at else None,
    }


def create_notification_idempotent(
    db: Session,
    *,
    household_id: str,
    notification_type: str,
    severity: str,
    title: str,
    message: str,
    dedup_key: str,
    event_id: str | None = None,
    revision_id: str | None = None,
) -> HouseholdNotification:
    """Create a notification once per (household_id, dedup_key); return existing on duplicate."""
    existing = db.scalar(
        select(HouseholdNotification).where(
            HouseholdNotification.household_id == household_id,
            HouseholdNotification.dedup_key == dedup_key,
        )
    )
    if existing is not None:
        return existing

    notif = HouseholdNotification(
        household_id=household_id,
        event_id=event_id,
        revision_id=revision_id,
        notification_type=notification_type,
        severity=severity,
        title=title[:200],
        message=message,
        status="unread",
        dedup_key=dedup_key[:160],
    )
    db.add(notif)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        found = db.scalar(
            select(HouseholdNotification).where(
                HouseholdNotification.household_id == household_id,
                HouseholdNotification.dedup_key == dedup_key,
            )
        )
        if found is not None:
            return found
        raise
    return notif


def list_notifications(
    db: Session,
    *,
    household_id: str,
    include_dismissed: bool = False,
    limit: int = 50,
) -> list[dict[str, Any]]:
    stmt = select(HouseholdNotification).where(
        HouseholdNotification.household_id == household_id
    )
    if not include_dismissed:
        stmt = stmt.where(HouseholdNotification.status != "dismissed")
    rows = db.scalars(stmt.order_by(HouseholdNotification.created_at.desc()).limit(limit)).all()
    return [serialize_notification(r) for r in rows]


def mark_notification_status(
    db: Session,
    *,
    household_id: str,
    notification_id: str,
    new_status: str,
) -> dict[str, Any]:
    notif = db.scalar(
        select(HouseholdNotification).where(
            HouseholdNotification.id == notification_id,
            HouseholdNotification.household_id == household_id,
        )
    )
    if notif is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found in your household session.",
        )
    now = utcnow()
    notif.status = new_status
    if new_status == "read" and notif.read_at is None:
        notif.read_at = now
    if new_status in {"dismissed", "resolved"} and notif.resolved_at is None:
        notif.resolved_at = now
    db.commit()
    db.refresh(notif)
    return serialize_notification(notif)


def resolve_notifications_for_revision(
    db: Session,
    *,
    household_id: str,
    revision_id: str,
) -> None:
    rows = db.scalars(
        select(HouseholdNotification).where(
            HouseholdNotification.household_id == household_id,
            HouseholdNotification.revision_id == revision_id,
            HouseholdNotification.status.in_(("unread", "read")),
        )
    ).all()
    now = utcnow()
    for r in rows:
        r.status = "resolved"
        r.resolved_at = now
