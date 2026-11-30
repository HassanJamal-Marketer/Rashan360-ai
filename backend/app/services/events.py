"""Transactional household event recorder with idempotency protection."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.planning import HouseholdEvent


def record_household_event(
    db: Session,
    *,
    household_id: str,
    event_type: str,
    entity_type: str,
    entity_id: str,
    payload: dict[str, Any],
    idempotency_key: str,
) -> HouseholdEvent:
    """Stage a HouseholdEvent inside the caller's active DB transaction (idempotent)."""
    existing = db.scalar(
        select(HouseholdEvent).where(
            HouseholdEvent.household_id == household_id,
            HouseholdEvent.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing

    event = HouseholdEvent(
        household_id=household_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        event_payload=json.dumps(payload, default=str),
        event_status="pending",
        idempotency_key=idempotency_key,
    )
    db.add(event)
    return event
