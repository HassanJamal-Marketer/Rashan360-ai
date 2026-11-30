"""Phase 3 API, two-session isolation, CSRF protection, purchase idempotency, and event tests."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.services.seed import seed_reference_data


def _make_app(tmp_path: Path):
    db_file = tmp_path / "api_phase3.db"
    settings = Settings(
        _env_file=None,
        app_name="Rashan360 AI",
        app_env="test",
        app_version="0.1.0-test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        log_level="WARNING",
    )
    app = create_app(settings)
    Base.metadata.create_all(app.state.db_engine)
    with app.state.session_factory() as db:
        seed_reference_data(db)
    return app


def _csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("rashan360_csrf")
    assert token, "Expected CSRF cookie to be set by GET /api/v1/household"
    return {"X-CSRF-Token": token}


def test_public_catalog_and_utility_endpoints(tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    with TestClient(app) as client:
        assert len(client.get("/api/v1/cities").json()) == 10
        assert len(client.get("/api/v1/categories").json()) == 13
        assert len(client.get("/api/v1/products").json()) == 17
        assert client.get("/api/v1/products/white_sugar").status_code == 200
        assert client.get("/api/v1/products/does_not_exist").status_code == 404

        status_data = client.get("/api/v1/data-status").json()
        assert status_data["official_price_observations_count"] == 0
        assert status_data["official_feeds_status"] == "pending_phase4"

        norm = client.post("/api/v1/products/normalize", json={"text": "Cheeni 1000gm"}).json()
        assert norm["normalized_quantity"] == "1"
        assert norm["normalized_unit"] == "kg"

        conv = client.post(
            "/api/v1/units/convert", json={"multipack_expression": "6 x 500 ml"}
        ).json()
        assert conv["normalized_quantity"] == "3"
        assert conv["normalized_unit"] == "L"

        bad_conv = client.post(
            "/api/v1/units/convert",
            json={"quantity": "1", "from_unit": "kg", "to_unit": "L"},
        )
        assert bad_conv.status_code == 422


def test_two_session_isolation_csrf_purchases_and_events(tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    with TestClient(app) as client_a, TestClient(app) as client_b:
        # Initialize two independent sessions
        hh_a = client_a.get("/api/v1/household").json()
        hh_b = client_b.get("/api/v1/household").json()
        assert hh_a["id"] != hh_b["id"]

        # CSRF enforcement: mutation without X-CSRF-Token returns 403
        no_csrf = client_a.put("/api/v1/household", json={"household_size": 5})
        assert no_csrf.status_code == 403

        headers_a = _csrf_headers(client_a)
        headers_b = _csrf_headers(client_b)

        # Scenario A & B: Household in Lahore, 5 members, budget 25,000, opening spent 18,500 -> 6,500
        upd = client_a.put(
            "/api/v1/household",
            json={"city_id": "lahore", "household_size": 5},
            headers=headers_a,
        )
        assert upd.status_code == 200
        assert upd.json()["household_size"] == 5

        reset_dt = (date.today() + timedelta(days=12)).isoformat()
        budget_res = client_a.post(
            "/api/v1/budget",
            json={
                "reset_date": reset_dt,
                "allocated_budget_minor": 2500000,
                "opening_spending_minor": 1850000,
            },
            headers=headers_a,
        )
        assert budget_res.status_code == 201
        assert budget_res.json()["remaining_budget_minor"] == 650000

        # Scenario C: Add pantry items
        pantry_res = client_a.post(
            "/api/v1/pantry",
            json={"original_product_name": "Cooking Oil", "available_quantity": "500", "unit": "ml"},
            headers=headers_a,
        )
        assert pantry_res.status_code == 201
        assert Decimal(pantry_res.json()["normalized_quantity"]) == Decimal("0.5")
        assert pantry_res.json()["normalized_unit"] == "L"

        # Scenario E: Create private kiryana quotation with normalized unit price
        quot_res = client_a.post(
            "/api/v1/quotations",
            json={
                "shop_label": "Madina Kiryana",
                "city_id": "lahore",
                "quotation_date": date.today().isoformat(),
                "items": [
                    {
                        "original_product_name": "Cheeni",
                        "quantity": "500",
                        "unit": "g",
                        "quoted_price_minor": 10000,
                    }
                ],
            },
            headers=headers_a,
        )
        assert quot_res.status_code == 201
        quot_id = quot_res.json()["id"]
        assert quot_res.json()["items"][0]["normalized_unit_price"] == "200.0000"

        # Scenario F: Manual receipt does NOT deduct from household budget
        rec_res = client_a.post(
            "/api/v1/receipts",
            json={
                "store_label": "Lahore Mart",
                "city_id": "lahore",
                "receipt_date": date.today().isoformat(),
                "grand_total_minor": 150000,
                "items": [
                    {
                        "original_product_name": "White Sugar",
                        "quantity": "10",
                        "unit": "kg",
                        "unit_price_minor": 15000,
                        "line_total_minor": 150000,
                    }
                ],
            },
            headers=headers_a,
        )
        assert rec_res.status_code == 201
        rec_id = rec_res.json()["id"]
        assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 650000

        # Scenario G: Confirm purchase PKR 1,500 -> remaining 5,000; repeat is idempotent
        purch1 = client_a.post(
            "/api/v1/purchases",
            json={
                "optional_receipt_id": rec_id,
                "confirmed_total_minor": 150000,
                "idempotency_key": "purchase-key-001",
            },
            headers=headers_a,
        )
        assert purch1.status_code == 201
        assert purch1.json()["duplicate_prevented"] is False
        assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 500000

        purch2 = client_a.post(
            "/api/v1/purchases",
            json={
                "optional_receipt_id": rec_id,
                "confirmed_total_minor": 150000,
                "idempotency_key": "purchase-key-001",
            },
            headers=headers_a,
        )
        assert purch2.status_code == 201
        assert purch2.json()["duplicate_prevented"] is True
        assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 500000

        # Verify events recorded without duplicates
        events_a = client_a.get("/api/v1/events").json()
        event_types = [e["event_type"] for e in events_a]
        assert "BUDGET_CREATED" in event_types
        assert "PANTRY_UPDATED" in event_types
        assert event_types.count("PURCHASE_CONFIRMED") == 1

        # Session B isolation: cannot read or mutate Session A's private records
        assert client_b.get(f"/api/v1/quotations/{quot_id}").status_code == 404
        assert client_b.get(f"/api/v1/receipts/{rec_id}").status_code == 404
        assert client_b.get("/api/v1/pantry").json() == []
        assert client_b.get("/api/v1/budget").json() is None
        assert client_b.delete(f"/api/v1/pantry/{pantry_res.json()['id']}", headers=headers_b).status_code == 404

        # Session A data deletion clears its private records cleanly
        del_res = client_a.delete("/api/v1/household/data", headers=headers_a)
        assert del_res.status_code == 200
        assert client_a.get("/api/v1/pantry").json() == []
        assert client_a.get("/api/v1/budget").json() is None
