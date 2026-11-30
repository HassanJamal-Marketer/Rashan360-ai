"""Compatible price-change detection and transactional PRICE_SNAPSHOT_IMPORTED event emission."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.planning import PlanRevisionRequest, ShoppingPlan
from app.models.pricing import PriceObservation
from app.services.events import record_household_event


@dataclass(frozen=True)
class PriceChangeRecord:
    canonical_product_id: str
    city_id: str
    price_kind: str
    normalized_unit: str
    previous_price_minor: int | None
    new_price_minor: int
    absolute_change_minor: int | None
    percentage_change: str | None
    previous_date: date | None
    new_date: date
    is_first_observation: bool


def compute_price_changes(
    db: Session,
    *,
    city_id: str | None = None,
    canonical_product_id: str | None = None,
    price_kind: str = "PBS_AVERAGE",
    limit: int = 50,
) -> list[PriceChangeRecord]:
    """Compare the latest two compatible observations per (city, product, unit, price_kind, source)."""
    stmt = select(PriceObservation).where(
        PriceObservation.is_demo.is_(False),
        PriceObservation.optional_household_id.is_(None),
        PriceObservation.price_kind == price_kind,
    )
    if city_id:
        stmt = stmt.where(PriceObservation.city_id == city_id)
    if canonical_product_id:
        stmt = stmt.where(PriceObservation.canonical_product_id == canonical_product_id)

    rows = db.scalars(
        stmt.order_by(
            PriceObservation.observation_date.desc(),
            PriceObservation.created_at.desc(),
        )
    ).all()

    # Group strictly by compatible methodology/spec key:
    # (city_id, canonical_product_id, original_package_quantity, original_package_unit, price_kind, data_source_id)
    grouped: dict[tuple, list[PriceObservation]] = {}
    for r in rows:
        key = (
            r.city_id,
            r.canonical_product_id,
            str(r.original_package_quantity),
            r.original_package_unit,
            r.price_kind,
            r.data_source_id,
        )
        bucket = grouped.setdefault(key, [])
        if len(bucket) < 2 and all(b.observation_date != r.observation_date for b in bucket):
            bucket.append(r)

    changes: list[PriceChangeRecord] = []
    for bucket in grouped.values():
        latest = bucket[0]
        if len(bucket) < 2:
            changes.append(
                PriceChangeRecord(
                    canonical_product_id=latest.canonical_product_id,
                    city_id=latest.city_id,
                    price_kind=latest.price_kind,
                    normalized_unit=latest.normalized_unit,
                    previous_price_minor=None,
                    new_price_minor=latest.amount_minor,
                    absolute_change_minor=None,
                    percentage_change=None,
                    previous_date=None,
                    new_date=latest.observation_date,
                    is_first_observation=True,
                )
            )
            continue

        prev = bucket[1]
        diff = latest.amount_minor - prev.amount_minor
        pct: str | None = None
        if prev.amount_minor > 0:
            pct_dec = (
                (Decimal(diff) / Decimal(prev.amount_minor)) * Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            pct = f"{pct_dec:.2f}"

        changes.append(
            PriceChangeRecord(
                canonical_product_id=latest.canonical_product_id,
                city_id=latest.city_id,
                price_kind=latest.price_kind,
                normalized_unit=latest.normalized_unit,
                previous_price_minor=prev.amount_minor,
                new_price_minor=latest.amount_minor,
                absolute_change_minor=diff,
                percentage_change=pct,
                previous_date=prev.observation_date,
                new_date=latest.observation_date,
                is_first_observation=False,
            )
        )

    return changes[:limit]


def emit_price_snapshot_events(
    db: Session,
    *,
    data_source_id: str,
    source_document_id: str,
    observation_date: date,
    records_inserted: int,
) -> int:
    """Emit idempotent PRICE_SNAPSHOT_IMPORTED events for households with approved shopping plans."""
    approved_plans = db.scalars(
        select(ShoppingPlan).where(ShoppingPlan.plan_status == "approved")
    ).all()
    emitted = 0
    for plan in approved_plans:
        idemp = f"price_snapshot:{data_source_id}:{source_document_id}:{plan.household_id}"
        ev = record_household_event(
            db,
            household_id=plan.household_id,
            event_type="PRICE_SNAPSHOT_IMPORTED",
            entity_type="source_document",
            entity_id=source_document_id,
            payload={
                "data_source_id": data_source_id,
                "observation_date": observation_date.isoformat(),
                "records_inserted": records_inserted,
                "shopping_plan_id": plan.id,
            },
            idempotency_key=idemp,
        )
        db.flush()
        # Create revision candidate for Phase 10 consumption if not already present
        existing_rev = db.scalar(
            select(PlanRevisionRequest).where(
                PlanRevisionRequest.shopping_plan_id == plan.id,
                PlanRevisionRequest.triggering_event_id == ev.id,
            )
        )
        if not existing_rev:
            db.add(
                PlanRevisionRequest(
                    household_id=plan.household_id,
                    shopping_plan_id=plan.id,
                    triggering_event_id=ev.id,
                    revision_reason=f"Official price snapshot imported ({observation_date.isoformat()})",
                    processing_status="pending",
                )
            )
            emitted += 1
    return emitted
