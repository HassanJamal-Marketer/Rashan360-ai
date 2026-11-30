"""Independent Senior QA Audit suite for Phase 3 of Rashan360 AI."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models.planning import (
    HouseholdEvent,
    ShoppingPlan,
    ShoppingPlanVersion,
)
from app.models.pricing import PriceObservation
from app.services.events import record_household_event
from app.services.product_normalizer import ProductNormalizer
from app.services.seed import seed_reference_data
from app.services.unit_converter import UnitConverter


def _build_qa_app(tmp_path: Path):
    db_file = tmp_path / "qa_audit_phase3.db"
    settings = Settings(
        _env_file=None,
        app_name="Rashan360 AI",
        app_env="test",
        app_version="0.1.0-qa",
        database_url=f"sqlite:///{db_file.as_posix()}",
        log_level="WARNING",
    )
    app = create_app(settings)
    Base.metadata.create_all(app.state.db_engine)
    with app.state.session_factory() as db:
        seed_reference_data(db)
    return app


def _csrf(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("rashan360_csrf")
    assert token
    return {"X-CSRF-Token": token}


def test_qa_financial_chain_and_planned_spending_exclusion(tmp_path: Path) -> None:
    """Verify exact 25,000 -> 6,500 -> 5,000 (idempotent) -> 7,000 (+2,000 adj) -> 7,000 (3,000 proposed plan)."""
    app = _build_qa_app(tmp_path)
    with TestClient(app) as client:
        hh = client.get("/api/v1/household").json()
        headers = _csrf(client)
        reset_dt = (date.today() + timedelta(days=12)).isoformat()

        # 1. Budget 25,000, opening 18,500 -> 6,500
        b1 = client.post(
            "/api/v1/budget",
            json={
                "reset_date": reset_dt,
                "allocated_budget_minor": 2500000,
                "opening_spending_minor": 1850000,
            },
            headers=headers,
        ).json()
        assert b1["remaining_budget_minor"] == 650000
        assert b1["remaining_budget_pkr"] == "6500.00"

        # 2. Confirmed purchase 1,500 -> 5,000
        p1 = client.post(
            "/api/v1/purchases",
            json={"confirmed_total_minor": 150000, "idempotency_key": "qa-purch-1"},
            headers=headers,
        ).json()
        assert p1["duplicate_prevented"] is False
        assert client.get("/api/v1/budget").json()["remaining_budget_minor"] == 500000

        # 3. Repeat same purchase -> stays 5,000
        p2 = client.post(
            "/api/v1/purchases",
            json={"confirmed_total_minor": 150000, "idempotency_key": "qa-purch-1"},
            headers=headers,
        ).json()
        assert p2["duplicate_prevented"] is True
        assert client.get("/api/v1/budget").json()["remaining_budget_minor"] == 500000

        # 4. Confirmed budget adjustment +2,000 -> 7,000
        adj = client.post(
            "/api/v1/budget/adjustments",
            json={
                "adjustment_amount_minor": 200000,
                "adjustment_reason": "Extra grocery allocation",
                "confirmation_status": "confirmed",
                "idempotency_key": "qa-adj-1",
            },
            headers=headers,
        ).json()
        assert adj["remaining_budget_minor"] == 700000
        assert adj["remaining_budget_pkr"] == "7000.00"

        # 5. Proposed shopping plan costing PKR 3,000 MUST NOT reduce actual balance (remains 7,000)
        with app.state.session_factory() as db:
            plan = ShoppingPlan(
                household_id=hh["id"],
                budget_cycle_id=b1["id"],
                plan_status="proposed",
            )
            db.add(plan)
            db.flush()
            v1 = ShoppingPlanVersion(
                shopping_plan_id=plan.id,
                version_number=1,
                estimated_total_minor=300000,
                available_budget_minor=700000,
                approval_status="proposed",
            )
            db.add(v1)
            db.commit()

        assert client.get("/api/v1/budget").json()["remaining_budget_minor"] == 700000
        assert len(client.get("/api/v1/plans").json()) == 1


def test_qa_all_seven_normalization_cases() -> None:
    """Verify all 7 multilingual normalization and multipack cases preserve source text."""
    norm = ProductNormalizer(UnitConverter())

    cases = [
        ("Cheeni 1000gm", Decimal("1"), "kg", "mass", 1),
        ("Sugar 1KG", Decimal("1"), "kg", "mass", 1),
        ("چینی ۱ کلو", Decimal("1"), "kg", "mass", 1),
        ("Aata 20 KG", Decimal("20"), "kg", "mass", 1),
        ("Doodh 500 ML", Decimal("0.5"), "L", "volume", 1),
        ("Anday 2 Darjan", Decimal("24"), "unit", "count", 1),
        ("6 x 500 ml", Decimal("3"), "L", "volume", 6),
    ]
    for raw, expected_qty, expected_unit, expected_dim, expected_pkg in cases:
        res = norm.normalize(raw)
        assert res.original_text == raw
        assert res.normalized_quantity == expected_qty, f"Failed qty on {raw}"
        assert res.normalized_unit == expected_unit, f"Failed unit on {raw}"
        assert res.dimension == expected_dim, f"Failed dim on {raw}"
        assert res.package_count == expected_pkg, f"Failed pkg count on {raw}"


def test_qa_events_rollback_safety_plan_immutability_and_session_plan_isolation(
    tmp_path: Path,
) -> None:
    """Verify requirement events, rollback orphan-event safety, plan version uniqueness, and 2-session plan isolation."""
    app = _build_qa_app(tmp_path)

    # Confirm zero fabricated official prices seeded
    with app.state.session_factory() as db:
        obs_count = db.scalar(select(func.count()).select_from(PriceObservation)) or 0
        assert obs_count == 0

    with TestClient(app) as client_a, TestClient(app) as client_b:
        hh_a = client_a.get("/api/v1/household").json()
        client_b.get("/api/v1/household")
        headers_a = _csrf(client_a)
        headers_b = _csrf(client_b)

        # Requirement creation emits REQUIREMENT_UPDATED event
        req_res = client_a.post(
            "/api/v1/requirements",
            json={
                "original_product_name": "White Sugar",
                "required_quantity": "2",
                "unit": "kg",
                "priority": "essential",
            },
            headers=headers_a,
        )
        assert req_res.status_code == 201
        req_id = req_res.json()["id"]
        assert any(
            e["event_type"] == "REQUIREMENT_UPDATED"
            for e in client_a.get("/api/v1/events").json()
        )

        # Session B cannot delete Session A's requirement
        assert (
            client_b.delete(f"/api/v1/requirements/{req_id}", headers=headers_b).status_code
            == 404
        )

        # Create approved plan version for Session A; verify Session B cannot read it
        reset_dt = (date.today() + timedelta(days=10)).isoformat()
        b_a = client_a.post(
            "/api/v1/budget",
            json={"reset_date": reset_dt, "allocated_budget_minor": 1000000},
            headers=headers_a,
        ).json()

        with app.state.session_factory() as db:
            plan = ShoppingPlan(
                household_id=hh_a["id"],
                budget_cycle_id=b_a["id"],
                plan_status="approved",
            )
            db.add(plan)
            db.flush()
            v1 = ShoppingPlanVersion(
                shopping_plan_id=plan.id,
                version_number=1,
                estimated_total_minor=400000,
                available_budget_minor=1000000,
                approval_status="approved",
            )
            db.add(v1)
            db.flush()
            plan.active_version_id = v1.id
            db.commit()
            plan_id = plan.id

            # Duplicate version_number=1 is blocked by uq_plan_version_num (immutability guard)
            dup_v1 = ShoppingPlanVersion(
                shopping_plan_id=plan_id,
                version_number=1,
                estimated_total_minor=999999,
                available_budget_minor=1000000,
                approval_status="proposed",
            )
            db.add(dup_v1)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            # Failed transaction rollback must NOT leave orphan HouseholdEvent
            before_events = (
                db.scalar(
                    select(func.count())
                    .select_from(HouseholdEvent)
                    .where(HouseholdEvent.household_id == hh_a["id"])
                )
                or 0
            )
            record_household_event(
                db,
                household_id=hh_a["id"],
                event_type="PANTRY_UPDATED",
                entity_type="pantry_item",
                entity_id="orphan-test",
                payload={"should": "rollback"},
                idempotency_key="orphan-rollback-key",
            )
            db.rollback()
            after_events = (
                db.scalar(
                    select(func.count())
                    .select_from(HouseholdEvent)
                    .where(HouseholdEvent.household_id == hh_a["id"])
                )
                or 0
            )
            assert after_events == before_events

        # Session B cannot read Session A's shopping plan
        assert client_b.get(f"/api/v1/plans/{plan_id}").status_code == 404
        assert client_b.get("/api/v1/plans").json() == []
