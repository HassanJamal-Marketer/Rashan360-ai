"""Phase 11 PricePulse, Personal Inflation & Spending Analytics Test Suite.

Covers:
- Synthetic Fixture A: Personal Inflation (4200 -> 4600, +400, index 109.523810, 9.52%, 100% coverage)
- Synthetic Fixture B: Inflation Contributions (Flour 100, Rice 150, Oil 150; pp contributions sum to total)
- Synthetic Fixture C: Missing Price Data (2/3 = 66.67%, full unavailable, matched-subset 2700 -> 2950 = 9.26%)
- Synthetic Fixture D: Purchasing Power (5000 -> 5500: 10.00% inflation vs 90.91% purchasing power / 9.09% loss)
- Synthetic Fixture E & F: Confirmed Spending, Opening Spending, Category Reconciliation, Unconfirmed/Planned Exclusion
- Basket Versioning Immutability (v1 frozen when v2 created)
- Authentic PBS Verification (Nov 12/19/26 2026, Nov 26 Lahore sugar 140/144.03/150, >=5 weekly changes, Lahore vs Sargodha)
- Edge Cases (zero baseline, incompatible units, zero allocation, negative balance, zero elapsed days, expired cycle, no NaN/Inf)
- Security & Isolation (Two-household isolation, CSRF protection on POST /analytics/baskets)
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.main import create_app
from app.models.catalog import CanonicalProduct, City, ProductCategory
from app.models.household import BudgetCycle, Household, HouseholdSession
from app.models.operations import Receipt
from app.models.planning import Purchase, PurchaseItem, ShoppingPlan, ShoppingPlanVersion
from app.models.pricing import DataSource, PriceObservation
from app.models.base import utcnow
from app.services.analytics.basket_index import (
    add_personal_basket_version,
    calculate_personal_basket_history,
    calculate_personal_basket_index,
    create_personal_basket,
)
from app.services.analytics.city_comparison import compare_city_prices
from app.services.analytics.market_trends import compute_price_change, get_market_movers, get_market_price_trends
from app.services.analytics.purchasing_power import calculate_purchasing_power
from app.services.analytics.spending_analytics import (
    generate_household_insights,
    get_confirmed_spending_summary,
)
from app.utils.finance import pkr_to_minor


def _make_settings(db_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        app_env="test",
        secret_key="test-secret-phase11",
    )


def _seed_ref_and_household(db: Session, hh_id: str = "hh-p11") -> tuple[Household, DataSource]:
    cities = [
        City(id="lahore", canonical_name="Lahore", province="Punjab", verification_status="verified"),
        City(id="sargodha", canonical_name="Sargodha", province="Punjab", verification_status="verified"),
    ]
    cats = [
        ProductCategory(id="flour_grains", canonical_name="Flour and grains"),
        ProductCategory(id="rice", canonical_name="Rice"),
        ProductCategory(id="oil_ghee", canonical_name="Cooking oil and ghee"),
        ProductCategory(id="eggs", canonical_name="Eggs"),
    ]
    ds = DataSource(id="ds-synth-pbs", source_name="Synthetic PBS Test", source_type="pbs_spi", verification_status="verified")
    for obj in [*cities, *cats, ds]:
        db.merge(obj)
    db.flush()

    prods = [
        CanonicalProduct(id="wheat_flour", category_id="flour_grains", canonical_name="Wheat Flour", product_type="flour", base_unit="kg", verification_status="verified"),
        CanonicalProduct(id="basmati_rice", category_id="rice", canonical_name="Basmati Rice", product_type="rice", base_unit="kg", verification_status="verified"),
        CanonicalProduct(id="cooking_oil", category_id="oil_ghee", canonical_name="Cooking Oil", product_type="oil", base_unit="L", verification_status="verified"),
        CanonicalProduct(id="eggs", category_id="eggs", canonical_name="Eggs", product_type="eggs", base_unit="unit", verification_status="verified"),
    ]
    for p in prods:
        db.merge(p)
    db.flush()

    sess = HouseholdSession(
        id=f"sess-{hh_id}",
        token_hash=f"tok-{hh_id}",
        expires_at=utcnow() + timedelta(days=30),
    )
    db.merge(sess)
    db.flush()

    hh = Household(id=hh_id, session_id=sess.id, city_id="lahore", household_size=4)
    db.merge(hh)
    db.commit()
    return hh, ds


def _add_obs(
    db: Session,
    *,
    ds_id: str,
    city_id: str,
    product_id: str,
    obs_date: date,
    unit: str,
    unit_price_pkr: str,
    price_kind: str = "PBS_AVERAGE",
) -> None:
    up = Decimal(unit_price_pkr)
    db.add(
        PriceObservation(
            canonical_product_id=product_id,
            city_id=city_id,
            data_source_id=ds_id,
            price_kind=price_kind,
            amount_minor=pkr_to_minor(unit_price_pkr),
            original_package_quantity=Decimal("1"),
            original_package_unit=unit,
            normalized_quantity=Decimal("1"),
            normalized_unit=unit,
            normalized_unit_price=up,
            observation_date=obs_date,
            is_demo=False,
            dedup_key=f"{city_id}:{product_id}:{price_kind}:{obs_date.isoformat()}:{unit}",
        )
    )


@pytest.fixture()
def isolated_db(tmp_path: Path):
    db_path = tmp_path / "phase11_test.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)
    yield sf, db_path
    engine.dispose()


# ---------------------------------------------------------------------------
# FIXTURES A, B, C & BASKET VERSIONING IMMUTABILITY
# ---------------------------------------------------------------------------
def test_fixtures_a_b_c_personal_inflation_contributions_missing_and_versioning(isolated_db):
    sf, _ = isolated_db
    d_base = date(2026, 11, 12)
    d_curr = date(2026, 11, 26)

    with sf() as db:
        hh, ds = _seed_ref_and_household(db, "hh-abc")
        # Baseline: Flour 120, Rice 300, Oil 500
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="wheat_flour", obs_date=d_base, unit="kg", unit_price_pkr="120")
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="basmati_rice", obs_date=d_base, unit="kg", unit_price_pkr="300")
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="cooking_oil", obs_date=d_base, unit="L", unit_price_pkr="500")
        # Current: Flour 130, Rice 330, Oil 550
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="wheat_flour", obs_date=d_curr, unit="kg", unit_price_pkr="130")
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="basmati_rice", obs_date=d_curr, unit="kg", unit_price_pkr="330")
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="cooking_oil", obs_date=d_curr, unit="L", unit_price_pkr="550")
        db.commit()

        basket = create_personal_basket(
            db,
            household_id=hh.id,
            name="Fixture A Staples",
            city_id="lahore",
            baseline_date=d_base,
            items=[
                {"canonical_product_id": "wheat_flour", "fixed_quantity": "10", "normalized_unit": "kg"},
                {"canonical_product_id": "basmati_rice", "fixed_quantity": "5", "normalized_unit": "kg"},
                {"canonical_product_id": "cooking_oil", "fixed_quantity": "3", "normalized_unit": "L"},
            ],
        )
        v1_id = basket["active_version_id"]

        # FIXTURE A
        idx = calculate_personal_basket_index(db, household_id=hh.id, basket_id=basket["id"], current_date=d_curr)
        assert idx["coverage"]["is_complete_coverage"] is True
        assert idx["coverage"]["coverage_pct"] == "100.00"
        fb = idx["full_basket"]
        assert fb["available"] is True
        assert fb["baseline_basket_pkr"] == "4200.00"
        assert fb["current_basket_pkr"] == "4600.00"
        assert fb["additional_funds_required_pkr"] == "400.00"
        assert fb["basket_index"].startswith("109.5238")
        assert fb["personal_inflation_display"] == "9.52"
        assert "not official Pakistan CPI" in fb["label"]

        # FIXTURE B: Contributions sum to exact PKR 400 and 9.5238... pts
        by_prod = {c["product_id"]: c for c in idx["contributions"]}
        assert by_prod["wheat_flour"]["cost_change_pkr"] == "100.00"
        assert by_prod["basmati_rice"]["cost_change_pkr"] == "150.00"
        assert by_prod["cooking_oil"]["cost_change_pkr"] == "150.00"
        assert by_prod["wheat_flour"]["percentage_point_contribution_display"] == "2.38"
        assert by_prod["basmati_rice"]["percentage_point_contribution_display"] == "3.57"
        assert by_prod["cooking_oil"]["percentage_point_contribution_display"] == "3.57"
        assert sum(c["cost_change_minor"] for c in idx["contributions"]) == pkr_to_minor("400")

        # Basket History (baseline = 100.00, current = 109.52)
        hist = calculate_personal_basket_history(db, household_id=hh.id, basket_id=basket["id"])
        assert hist["period_count"] == 2
        assert hist["points"][0]["basket_index_display"] == "100.00"
        assert hist["points"][1]["basket_index_display"] == "109.52"

        # Basket Versioning Immutability: create v2 with doubled flour; verify v1 unchanged!
        updated = add_personal_basket_version(
            db,
            household_id=hh.id,
            basket_id=basket["id"],
            baseline_date=d_base,
            items=[
                {"canonical_product_id": "wheat_flour", "fixed_quantity": "20", "normalized_unit": "kg"},
                {"canonical_product_id": "basmati_rice", "fixed_quantity": "5", "normalized_unit": "kg"},
                {"canonical_product_id": "cooking_oil", "fixed_quantity": "3", "normalized_unit": "L"},
            ],
        )
        assert updated["active_version"]["version_number"] == 2
        idx_v1_after = calculate_personal_basket_index(
            db, household_id=hh.id, basket_id=basket["id"], version_id=v1_id, current_date=d_curr
        )
        assert idx_v1_after["full_basket"]["baseline_basket_pkr"] == "4200.00"
        idx_v2 = calculate_personal_basket_index(
            db, household_id=hh.id, basket_id=basket["id"], current_date=d_curr
        )
        assert idx_v2["full_basket"]["baseline_basket_pkr"] == "5400.00"

        # FIXTURE C: Remove current cooking_oil observation -> 2 of 3 (66.67%), full unavailable, matched-subset 9.26%
        db.query(PriceObservation).filter_by(
            canonical_product_id="cooking_oil", observation_date=d_curr
        ).delete()
        db.commit()

        idx_partial = calculate_personal_basket_index(
            db, household_id=hh.id, basket_id=basket["id"], version_id=v1_id, current_date=d_curr
        )
        assert idx_partial["coverage"]["matched_item_count"] == 2
        assert idx_partial["coverage"]["total_item_count"] == 3
        assert idx_partial["coverage"]["coverage_pct"] == "66.67"
        assert idx_partial["coverage"]["is_complete_coverage"] is False
        assert idx_partial["coverage"]["missing_current_items"] == ["cooking_oil"]
        assert idx_partial["full_basket"]["available"] is False
        assert idx_partial["full_basket"]["personal_inflation_display"] is None

        ms = idx_partial["matched_subset"]
        assert ms is not None
        assert ms["baseline_matched_pkr"] == "2700.00"
        assert ms["current_matched_pkr"] == "2950.00"
        assert ms["matched_subset_inflation_display"] == "9.26"
        assert "NOT full basket inflation" in ms["label"]


# ---------------------------------------------------------------------------
# FIXTURE D: PURCHASING POWER (10% inflation vs 9.09% purchasing power loss)
# ---------------------------------------------------------------------------
def test_fixture_d_purchasing_power_exact():
    pp = calculate_purchasing_power(
        baseline_basket_minor=pkr_to_minor("5000"),
        current_basket_minor=pkr_to_minor("5500"),
        fixed_budget_minor=pkr_to_minor("5000"),
    )
    assert pp["available"] is True
    assert pp["basket_inflation_display"] == "10.00"
    assert pp["purchasing_power_display"] == "90.91"
    assert pp["purchasing_power_loss_display"] == "9.09"
    assert pp["additional_funds_required_pkr"] == "500.00"
    assert pp["basket_inflation_display"] != pp["purchasing_power_loss_display"]


# ---------------------------------------------------------------------------
# FIXTURES E & F: SPENDING ACCOUNTING & CATEGORY RECONCILIATION
# ---------------------------------------------------------------------------
def test_fixtures_e_f_spending_and_category_reconciliation(isolated_db):
    sf, _ = isolated_db
    today = date.today()
    with sf() as db:
        hh, _ = _seed_ref_and_household(db, "hh-ef")
        cycle = BudgetCycle(
            household_id=hh.id,
            cycle_start_date=today - timedelta(days=10),
            reset_date=today + timedelta(days=20),
            allocated_budget_minor=pkr_to_minor("25000"),
            opening_spending_minor=pkr_to_minor("18500"),
            status="active",
        )
        db.add(cycle)
        db.flush()

        # Confirmed purchase 1: Flour 1250
        p1 = Purchase(
            household_id=hh.id,
            budget_cycle_id=cycle.id,
            purchase_date=today - timedelta(days=2),
            confirmed_total_minor=pkr_to_minor("1250"),
            confirmation_status="confirmed",
            idempotency_key="p11-flour-1",
        )
        db.add(p1)
        db.flush()
        db.add(
            PurchaseItem(
                purchase_id=p1.id,
                canonical_product_id="wheat_flour",
                quantity=Decimal("10"),
                unit="kg",
                actual_cost_minor=pkr_to_minor("1250"),
            )
        )

        # Confirmed purchase 2: Eggs 300
        p2 = Purchase(
            household_id=hh.id,
            budget_cycle_id=cycle.id,
            purchase_date=today - timedelta(days=1),
            confirmed_total_minor=pkr_to_minor("300"),
            confirmation_status="confirmed",
            idempotency_key="p11-eggs-1",
        )
        db.add(p2)
        db.flush()
        db.add(
            PurchaseItem(
                purchase_id=p2.id,
                canonical_product_id="eggs",
                quantity=Decimal("12"),
                unit="unit",
                actual_cost_minor=pkr_to_minor("300"),
            )
        )

        # Unconfirmed receipt MUST NOT be counted as spent
        db.add(
            Receipt(
                household_id=hh.id,
                city_id="lahore",
                store_label="Unconfirmed Mart",
                receipt_date=today,
                grand_total_minor=pkr_to_minor("4000"),
                confirmation_status="draft",
            )
        )

        # Approved (but unpurchased) plan with PKR 500 protected reserve MUST NOT be counted as spent
        plan = ShoppingPlan(household_id=hh.id, budget_cycle_id=cycle.id, plan_status="approved")
        db.add(plan)
        db.flush()
        ver = ShoppingPlanVersion(
            shopping_plan_id=plan.id,
            version_number=1,
            estimated_total_minor=pkr_to_minor("3200"),
            protected_reserve_minor=pkr_to_minor("500"),
            approval_status="approved",
        )
        db.add(ver)
        db.flush()
        plan.active_version_id = ver.id

        # Proposed plan MUST NOT be counted as spent
        db.add(ShoppingPlan(household_id=hh.id, budget_cycle_id=cycle.id, plan_status="proposed"))
        db.commit()

        summary = get_confirmed_spending_summary(db, household_id=hh.id, reference_date=today)
        sp = summary["spending"]
        util = summary["budget_utilization"]

        # FIXTURE E exact values
        assert sp["opening_confirmed_spending_pkr"] == "18500.00"
        assert sp["recorded_confirmed_purchases_pkr"] == "1550.00"
        assert sp["total_accounted_spending_pkr"] == "20050.00"
        assert sp["unallocated_historical_spending_pkr"] == "18500.00"
        assert util["actual_remaining_budget_pkr"] == "4950.00"
        assert util["utilization_pct"] == "80.20"
        assert util["protected_reserve_pkr"] == "500.00"
        assert util["available_planning_pkr"] == "4450.00"

        # FIXTURE F category reconciliation (1250 + 300 = 1550; opening 18500 NOT in categories)
        cats = {c["category_id"]: c["amount_pkr"] for c in summary["categories"]}
        assert cats == {"flour_grains": "1250.00", "eggs": "300.00"}
        assert sp["category_reconciled_total_pkr"] == "1550.00"

        # Deterministic insights work without Gemini
        ins = generate_household_insights(db, household_id=hh.id, reference_date=today)
        assert ins["source"] == "deterministic_rules"
        assert any("80.20%" in i["message"] for i in ins["insights"])


# ---------------------------------------------------------------------------
# AUTHENTIC PBS VERIFICATION (READ-ONLY ON LIVE rashan360.db)
# ---------------------------------------------------------------------------
def test_authentic_pbs_database_verification():
    real_db = Path(__file__).resolve().parents[1] / "rashan360.db"
    if not real_db.exists():
        pytest.skip("Authentic rashan360.db not present")

    engine = create_db_engine(f"sqlite:///{real_db.as_posix()}")
    sf = create_session_factory(engine)
    try:
        with sf() as db:
            # 1. Verify Nov 12, 19, 26 2026 Lahore white_sugar (Nov 26: 140 / 144.03 / 150)
            tr = get_market_price_trends(
                db, city_id="lahore", product_id="white_sugar", price_kind="PBS_AVERAGE"
            )
            assert tr["available_dates"] == ["2026-11-12", "2026-11-19", "2026-11-26"]
            nov26 = tr["series"][-1]
            assert nov26["pbs_minimum_pkr"] == "140.00"
            assert nov26["pbs_average_pkr"] == "144.03"
            assert nov26["pbs_maximum_pkr"] == "150.00"

            # 2. Verify >= 5 authentic weekly comparable changes in Lahore
            movers = get_market_movers(db, city_id="lahore", price_kind="PBS_AVERAGE", limit=20)
            assert movers["comparable_count"] >= 5
            assert movers["baseline_date"] == "2026-11-19"
            assert movers["current_date"] == "2026-11-26"

            # 3. Verify genuine city comparison (Lahore vs Sargodha for white_sugar)
            cc = compare_city_prices(
                db,
                product_id="white_sugar",
                reference_city_id="lahore",
                price_kind="PBS_AVERAGE",
                city_ids=["lahore", "sargodha"],
            )
            assert cc["observation_date"] == "2026-11-26"
            assert cc["city_count"] == 2
            city_prices = {c["city_id"]: c["observed_price_pkr"] for c in cc["cities"]}
            assert city_prices["lahore"] == "144.03"
            assert city_prices["sargodha"] == "140.00"
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# EDGE CASES & SECURITY ISOLATION
# ---------------------------------------------------------------------------
def test_edge_cases_and_security_isolation(isolated_db):
    sf, db_path = isolated_db
    # Zero baseline / invalid math -> unavailable, never NaN or Infinity
    zero_chg = compute_price_change(Decimal("0"), Decimal("100"))
    assert zero_chg["available"] is False
    assert zero_chg["percentage_change"] is None

    zero_pp = calculate_purchasing_power(baseline_basket_minor=0, current_basket_minor=550000)
    assert zero_pp["available"] is False
    assert zero_pp["purchasing_power_pct"] is None

    # Zero allocation, negative remaining balance, zero elapsed days, expired cycle
    today = date.today()
    with sf() as db:
        hh, ds = _seed_ref_and_household(db, "hh-edge")
        cycle = BudgetCycle(
            household_id=hh.id,
            cycle_start_date=today,
            reset_date=today - timedelta(days=1),  # expired
            allocated_budget_minor=0,
            opening_spending_minor=pkr_to_minor("500"),
            status="active",
        )
        db.add(cycle)
        db.commit()

        sp = get_confirmed_spending_summary(db, household_id=hh.id, reference_date=today)
        assert sp["budget_utilization"]["utilization_pct"] is None
        assert sp["budget_utilization"]["actual_remaining_budget_pkr"] == "-500.00"
        assert sp["spending_pace"]["elapsed_days"] == 0
        assert sp["spending_pace"]["average_accounted_spending_per_day_pkr"] is None
        assert sp["spending_pace"]["is_cycle_expired"] is True

        # Add baseline/current obs for API test
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="wheat_flour", obs_date=date(2026, 11, 12), unit="kg", unit_price_pkr="120")
        _add_obs(db, ds_id=ds.id, city_id="lahore", product_id="wheat_flour", obs_date=date(2026, 11, 26), unit="kg", unit_price_pkr="130")
        db.commit()

    # Two-session isolation & CSRF enforcement via live FastAPI TestClient
    app = create_app(_make_settings(db_path))
    client_a = TestClient(app)
    client_b = TestClient(app)

    r_boot_a = client_a.get("/api/v1/analytics/baskets")
    assert r_boot_a.status_code == 200
    csrf_a = client_a.cookies.get("rashan360_csrf")
    assert csrf_a

    payload = {
        "name": "Household A Private Basket",
        "city_id": "lahore",
        "baseline_date": "2026-11-12",
        "items": [{"canonical_product_id": "wheat_flour", "fixed_quantity": "10", "normalized_unit": "kg"}],
    }

    # Missing CSRF -> 403
    assert client_a.post("/api/v1/analytics/baskets", json=payload).status_code == 403

    # Valid CSRF -> 201
    r_create = client_a.post(
        "/api/v1/analytics/baskets",
        json=payload,
        headers={"X-CSRF-Token": csrf_a},
    )
    assert r_create.status_code == 201
    basket_id = r_create.json()["id"]

    # Household B CANNOT list or read Household A's basket (404)
    assert client_b.get("/api/v1/analytics/baskets").json() == []
    assert client_b.get(f"/api/v1/analytics/baskets/{basket_id}").status_code == 404
    assert client_b.get(f"/api/v1/analytics/baskets/{basket_id}/index").status_code == 404
    assert not math.isnan(float(client_a.get(f"/api/v1/analytics/baskets/{basket_id}/index").json()["full_basket"]["basket_index_display"]))
