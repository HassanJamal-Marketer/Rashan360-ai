"""Durable SQLite Transactional Outbox Event Processor (Sections 8-10, 41, 43).

Guarantees:
- Atomic event claims via thread lock + conditional UPDATE (`rowcount == 1`).
- Bounded retry policy (`retry_count < max_retries` -> `failed_retryable`, else `failed_terminal`).
- Abandoned claim recovery after restarts (`recover_stale_claims`).
- Zero infinite event loops (lifecycle echo events ignored by event_classifier).
- Works 100% deterministically without Gemini.
"""

from __future__ import annotations

import threading
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.household import Household
from app.models.planning import HouseholdEvent, ShoppingPlan, ShoppingPlanItem, ShoppingPlanVersion
from app.optimization.models import CandidateOffer
from app.services.adaptive.event_classifier import classify_event_relevance
from app.services.adaptive.notification_service import create_notification_idempotent
from app.services.adaptive.replanning_service import (
    _get_active_approved_plan,
    _load_original_plan_items,
    evaluate_and_replan_household,
)

_CLAIM_LOCK = threading.Lock()


def recover_stale_claims(db: Session, *, stale_after_seconds: int = 120) -> int:
    """Reset abandoned 'processing' claims older than stale_after_seconds back to 'failed_retryable'."""
    cutoff = utcnow() - timedelta(seconds=stale_after_seconds)
    rows = db.scalars(
        select(HouseholdEvent).where(HouseholdEvent.event_status == "processing")
    ).all()
    recovered = 0
    for ev in rows:
        if ev.claimed_at is None:
            ev.event_status = "failed_retryable"
            ev.claimed_by = None
            recovered += 1
            continue
        claimed = ev.claimed_at
        cmp_cutoff = cutoff.replace(tzinfo=None) if claimed.tzinfo is None else cutoff
        if claimed <= cmp_cutoff:
            ev.event_status = "failed_retryable"
            ev.claimed_by = None
            ev.processing_note = "Recovered abandoned processing claim after restart."
            recovered += 1
    if recovered:
        db.commit()
    return recovered


def claim_event_atomically(
    db: Session,
    *,
    event_id: str,
    worker_id: str | None = None,
) -> bool:
    """Atomically claim a single pending/failed_retryable event (only 1 concurrent worker wins)."""
    wid = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
    now = utcnow()
    with _CLAIM_LOCK:
        upd = db.execute(
            update(HouseholdEvent)
            .where(
                HouseholdEvent.id == event_id,
                HouseholdEvent.event_status.in_(("pending", "failed_retryable")),
            )
            .values(event_status="processing", claimed_at=now, claimed_by=wid)
        )
        db.commit()
        return upd.rowcount == 1


def process_single_event(
    db: Session,
    *,
    event_id: str,
    worker_id: str | None = None,
    candidate_offers: list[CandidateOffer] | None = None,
    simulate_failure: bool = False,
) -> dict[str, Any]:
    """Claim and process a single durable HouseholdEvent."""
    if not claim_event_atomically(db, event_id=event_id, worker_id=worker_id):
        return {"event_id": event_id, "claimed": False, "status": "already_claimed_or_processed"}

    ev = db.get(HouseholdEvent, event_id)
    if ev is None:
        return {"event_id": event_id, "claimed": False, "status": "not_found"}

    try:
        if simulate_failure:
            raise RuntimeError("Simulated deterministic worker failure for retry verification.")

        hh = db.get(Household, ev.household_id)
        plan, orig_ver = _get_active_approved_plan(db, ev.household_id)
        plan_product_ids: set[str] = set()
        if orig_ver is not None:
            for it in _load_original_plan_items(db, orig_ver):
                if it.get("canonical_product_id"):
                    plan_product_ids.add(str(it["canonical_product_id"]))

        decision = classify_event_relevance(
            ev,
            household_city_id=hh.city_id if hh else None,
            plan_product_ids=plan_product_ids,
            has_approved_plan=(plan is not None and orig_ver is not None),
        )

        if decision.is_pbs_market_notice:
            create_notification_idempotent(
                db,
                household_id=ev.household_id,
                notification_type="PBS_MARKET_BENCHMARK_UPDATED",
                severity="info",
                title="PBS Weekly SPI statistical benchmark updated",
                message=decision.reason,
                dedup_key=f"pbs_notice:{ev.id}",
                event_id=ev.id,
            )
            ev.event_status = "processed"
            ev.processed_at = utcnow()
            ev.processing_note = decision.reason
            db.commit()
            return {"event_id": ev.id, "claimed": True, "status": "processed", "pbs_notice": True}

        if not decision.should_evaluate_plan:
            ev.event_status = "ignored"
            ev.processed_at = utcnow()
            ev.processing_note = decision.reason
            db.commit()
            return {"event_id": ev.id, "claimed": True, "status": "ignored", "reason": decision.reason}

        eval_result = evaluate_and_replan_household(
            db,
            household_id=ev.household_id,
            triggering_event_ids=[ev.id],
            candidate_offers=candidate_offers,
        )
        ev.event_status = "processed"
        ev.processed_at = utcnow()
        ev.processing_note = f"Evaluated plan: {eval_result.get('plan_evaluation_status')}"
        db.commit()
        return {
            "event_id": ev.id,
            "claimed": True,
            "status": "processed",
            "evaluation": eval_result,
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        ev = db.get(HouseholdEvent, event_id)
        if ev is not None:
            ev.retry_count += 1
            ev.claimed_by = None
            ev.processing_note = f"Error ({type(exc).__name__}): {str(exc)[:200]}"
            ev.event_status = (
                "failed_terminal" if ev.retry_count >= ev.max_retries else "failed_retryable"
            )
            db.commit()
            return {
                "event_id": ev.id,
                "claimed": True,
                "status": ev.event_status,
                "retry_count": ev.retry_count,
            }
        return {"event_id": event_id, "claimed": True, "status": "failed"}


def process_pending_events_for_household(
    db: Session,
    *,
    household_id: str,
    candidate_offers: list[CandidateOffer] | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Process all pending/failed_retryable events for a household safely after a state mutation."""
    rows = db.scalars(
        select(HouseholdEvent)
        .where(
            HouseholdEvent.household_id == household_id,
            HouseholdEvent.event_status.in_(("pending", "failed_retryable")),
        )
        .order_by(HouseholdEvent.created_at.asc())
        .limit(limit)
    ).all()
    results: list[dict[str, Any]] = []
    for ev in rows:
        results.append(
            process_single_event(
                db,
                event_id=ev.id,
                candidate_offers=candidate_offers,
            )
        )
    return results
