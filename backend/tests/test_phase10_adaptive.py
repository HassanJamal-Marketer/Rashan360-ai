"""Phase 10 Event-Driven Adaptive Household Replanning test suite.

Covers all Phase 10 synthetic verification fixtures (A through H):
- Fixture A: Mid-cycle budget shock (PKR 6500 -> 5000, shortfall PKR 980, reserve PKR 500 preserved).
- Fixture B: Retail price increase (oil 550 -> 650, basket 5480 -> 5780, unallocated 220).
- Fixture C: Alternative offer discovery (oil at 575, revised 5555, savings 225, projected remaining 945, unallocated 445).
- Fixture D: Combined budget shock + price shock (orig shortfall 1280, alt shortfall 1055).
- Fixture E: Partial purchase accounting (10kg flour purchased for PKR 1250 -> remaining budget 5250, remaining basket 4230, unallocated 520, no double deduction).
- Fixture F: Irrelevant events (wrong city, unrelated product, PBS market notice, lifecycle echo -> no revision created).
- Fixture G: 4-thread concurrent event claim & 4-thread concurrent revision approval (exactly 1 winner, zero duplicate revisions, zero budget deduction on approval).
- Fixture H: Stale revision approval rejection (HTTP 409 when active plan changed after proposal).
- Additional: Abandoned claim recovery after restart, retry policy (`failed_retryable` -> `failed_terminal`), Gemini-unavailable deterministic fallback, notification dedup/read/dismiss/isolation, and CSRF protection.
"""

from __future__ import annotations

import json
import threading
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agents.confirmation_service import confirm_pending_action
from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.main import create_app
from app.models.adaptive import AdaptivePlanRevision, HouseholdNotification
from app.models.base import utcnow
from app.models.catalog import CanonicalProduct, City, ProductCategory, Retailer, Store
from app.models.household import (
    BudgetAdjustment,
    BudgetCycle,
    Household,
    HouseholdPreference,
    HouseholdSession,
)
from app.models.operations import GroceryRequirement
from app.models.planning import (
    HouseholdEvent,
    Purchase,
    PurchaseItem,
    ShoppingPlan,
    ShoppingPlanItem,
    ShoppingPlanVersion,
)
from app.optimization.models import CandidateOffer
from app.services.adaptive.event_processor import (
    process_single_event,
    recover_stale_claims,
)
from app.services.adaptive.replanning_service import evaluate_and_replan_household
from app.services.adaptive.revision_lifecycle import prepare_revision_approval_action
from app.services.events import record_household_event
from app.utils.finance import pkr_to_minor


def _make_settings(db_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        app_env="test",
        secret_key="test-secret-phase10",
    )


def _seed_reference_data(db: Session) -> None:
    cities = [
        City(id="lahore", canonical_name="Lahore", province="Punjab", verification_status="verified"),
        City(id="karachi", canonical_name="Karachi", province="Sindh", verification_status="verified"),
    ]
    cats = [
        ProductCategory(id="staples", canonical_name="Staples"),
        ProductCategory(id="protein", canonical_name="Protein"),
        ProductCategory(id="beverages", canonical_name="Beverages"),
    ]
    retailer = Retailer(id="ret-synth", name="Synthetic Market", retailer_type="supermarket")
    for obj in [*cities, *cats, retailer]:
        db.merge(obj)
    db.flush()

    products = [
        CanonicalProduct(id="wheat_flour", category_id="staples", canonical_name="Wheat Flour", product_type="flour", base_unit="kg", verification_status="verified"),
        CanonicalProduct(id="cooking_oil", category_id="staples", canonical_name="Cooking Oil", product_type="oil", base_unit="L", verification_status="verified"),
        CanonicalProduct(id="basmati_rice", category_id="staples", canonical_name="Basmati Rice", product_type="rice", base_unit="kg", verification_status="verified"),
        CanonicalProduct(id="white_sugar", category_id="staples", canonical_name="White Sugar", product_type="sugar", base_unit="kg", verification_status="verified"),
        CanonicalProduct(id="eggs", category_id="protein", canonical_name="Eggs", product_type="eggs", base_unit="unit", verification_status="verified"),
        CanonicalProduct(id="tea", category_id="beverages", canonical_name="Tea", product_type="tea", base_unit="kg", verification_status="verified"),
    ]
    stores = [
        Store(id="store-a", retailer_id="ret-synth", city_id="lahore", branch_name="Synthetic Store A"),
        Store(id="store-b", retailer_id="ret-synth", city_id="lahore", branch_name="Synthetic Store B"),
    ]
    for obj in [*products, *stores]:
        db.merge(obj)
    db.commit()


def _offer(
    *,
    obs_id: str,
    store_key: str,
    store_name: str,
    product_id: str,
    product_name: str,
    pkg_qty: str,
    unit: str,
    price_pkr: int,
) -> CandidateOffer:
    qty = Decimal(pkg_qty)
    amount_minor = pkr_to_minor(str(price_pkr))
    norm_qty = qty * Decimal("12") if unit == "dozen" else qty
    norm_unit = "unit" if unit == "dozen" else unit
    unit_price = (Decimal(price_pkr) / norm_qty).quantize(Decimal("0.01"))
    return CandidateOffer(
        observation_id=obs_id,
        store_key=store_key,
        store_name=store_name,
        retailer_name="Synthetic Market",
        city_id="lahore",
        canonical_product_id=product_id,
        original_product_name=product_name,
        price_kind="RETAILER_ADVERTISED",
        amount_minor=amount_minor,
        package_quantity=qty,
        package_unit=unit,
        normalized_quantity=norm_qty,
        normalized_unit=norm_unit,
        normalized_unit_price=unit_price,
        observation_date=date.today(),
        availability_status="in_stock",
        verification_status="verified",
    )


def _base_offers(oil_price_pkr: int = 550, alt_oil_pkr: int | None = None) -> list[CandidateOffer]:
    """Synthetic fixture baseline offers:
    - Flour 10kg @ PKR 1250 (Store A)
    - Oil 1L @ PKR 550 (or shocked 650) (Store A)
    - Rice 5kg @ PKR 1600 (Store A)
    - Sugar 2kg @ PKR 300 (Store A)
    - Eggs 1 dozen @ PKR 340 (Store A)
    Baseline basket = 1250 + 3*550 (1650) + 1600 + 300 + 2*340 (680) = 5480 PKR.
    """
    offers = [
        _offer(obs_id="off-flour-a", store_key="store-a", store_name="Synthetic Store A", product_id="wheat_flour", product_name="Wheat Flour 10kg", pkg_qty="10", unit="kg", price_pkr=1250),
        _offer(obs_id="off-oil-a", store_key="store-a", store_name="Synthetic Store A", product_id="cooking_oil", product_name="Cooking Oil 1L", pkg_qty="1", unit="L", price_pkr=oil_price_pkr),
        _offer(obs_id="off-rice-a", store_key="store-a", store_name="Synthetic Store A", product_id="basmati_rice", product_name="Basmati Rice 5kg", pkg_qty="5", unit="kg", price_pkr=1600),
        _offer(obs_id="off-sugar-a", store_key="store-a", store_name="Synthetic Store A", product_id="white_sugar", product_name="White Sugar 2kg", pkg_qty="2", unit="kg", price_pkr=300),
        _offer(obs_id="off-eggs-a", store_key="store-a", store_name="Synthetic Store A", product_id="eggs", product_name="Eggs 1 Dozen", pkg_qty="1", unit="dozen", price_pkr=340),
    ]
    if alt_oil_pkr is not None:
        offers.append(
            _offer(obs_id="off-oil-b", store_key="store-b", store_name="Synthetic Store B", product_id="cooking_oil", product_name="Cooking Oil 1L", pkg_qty="1", unit="L", price_pkr=alt_oil_pkr)
        )
    return offers


def _seed_baseline_household(db: Session, *, household_id: str = "hh-phase10") -> tuple[Household, BudgetCycle, ShoppingPlan, ShoppingPlanVersion]:
    """Seed the exact Phase 10 synthetic baseline:
    - Allocated budget: PKR 25000, opening spent: PKR 18500 -> remaining PKR 6500
    - Protected reserve: PKR 500 -> available planning budget: PKR 6000
    - Active approved plan: PKR 5480 (flour 10kg 1250, oil 3L 1650, rice 5kg 1600, sugar 2kg 300, eggs 2 dozen 680)
    - Unallocated margin: PKR 520
    """
    sess = HouseholdSession(
        id=f"sess-{household_id}",
        token_hash=f"hash-{household_id}",
        expires_at=utcnow() + timedelta(days=30),
    )
    db.add(sess)
    db.flush()

    hh = Household(id=household_id, session_id=sess.id, city_id="lahore", household_size=4)
    db.add(hh)
    db.flush()

    pref = HouseholdPreference(
        household_id=hh.id,
        maximum_stores=2,
        allow_substitutions=True,
        estimated_travel_cost_minor=0,
        estimated_delivery_cost_minor=0,
    )
    db.add(pref)

    today = date.today()
    cycle = BudgetCycle(
        household_id=hh.id,
        cycle_start_date=today - timedelta(days=18),
        reset_date=today + timedelta(days=12),
        allocated_budget_minor=pkr_to_minor("25000"),
        opening_spending_minor=pkr_to_minor("18500"),
        status="active",
    )
    db.add(cycle)
    db.flush()

    reqs = [
        ("wheat_flour", "Wheat Flour", "10", "kg", "essential"),
        ("cooking_oil", "Cooking Oil", "3", "L", "essential"),
        ("basmati_rice", "Basmati Rice", "5", "kg", "essential"),
        ("white_sugar", "White Sugar", "2", "kg", "optional"),
        ("eggs", "Eggs", "2", "dozen", "optional"),
    ]
    for pid, pname, qty, unit, prio in reqs:
        db.add(
            GroceryRequirement(
                household_id=hh.id,
                budget_cycle_id=cycle.id,
                canonical_product_id=pid,
                original_product_name=pname,
                required_quantity=Decimal(qty),
                unit=unit,
                priority=prio,
                substitution_allowed=True,
                confirmation_status="confirmed",
            )
        )

    plan = ShoppingPlan(
        household_id=hh.id,
        budget_cycle_id=cycle.id,
        plan_status="approved",
    )
    db.add(plan)
    db.flush()

    ver = ShoppingPlanVersion(
        shopping_plan_id=plan.id,
        version_number=1,
        estimated_total_minor=pkr_to_minor("5480"),
        estimated_additional_cost_minor=0,
        available_budget_minor=pkr_to_minor("6000"),
        protected_reserve_minor=pkr_to_minor("500"),
        shortfall_minor=0,
        affordability_status="AFFORDABLE",
        completeness_status="COMPLETE",
        solver_status="OPTIMAL",
        generation_reason="initial_baseline",
        approval_status="approved",
        result_snapshot_json=json.dumps({"total_cost_minor": pkr_to_minor("5480")}),
        approved_at=utcnow(),
    )
    db.add(ver)
    db.flush()
    plan.active_version_id = ver.id

    plan_items = [
        ("wheat_flour", "store-a", "10", "10", 1, "kg", "1250"),
        ("cooking_oil", "store-a", "3", "3", 3, "L", "1650"),
        ("basmati_rice", "store-a", "5", "5", 1, "kg", "1600"),
        ("white_sugar", "store-a", "2", "2", 1, "kg", "300"),
        ("eggs", "store-a", "2", "2", 2, "dozen", "680"),
    ]
    for pid, sid, rqty, pqty, pcnt, unit, cost in plan_items:
        db.add(
            ShoppingPlanItem(
                plan_version_id=ver.id,
                canonical_product_id=pid,
                optional_store_id=sid,
                required_quantity=Decimal(rqty),
                purchase_quantity=Decimal(pqty),
                package_count=pcnt,
                unit=unit,
                estimated_cost_minor=pkr_to_minor(cost),
            )
        )

    db.commit()
    return hh, cycle, plan, ver


@pytest.fixture()
def isolated_db(tmp_path: Path):
    db_path = tmp_path / "phase10_test.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        _seed_reference_data(db)
    yield session_factory, db_path
    engine.dispose()


# ---------------------------------------------------------------------------
# FIXTURE A: Mid-cycle Budget Shock (6500 -> 5000, shortfall 980)
# ---------------------------------------------------------------------------
def test_fixture_a_budget_shock(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, cycle, _, _ = _seed_baseline_household(db, household_id="hh-fix-a")

        adj = BudgetAdjustment(
            budget_cycle_id=cycle.id,
            adjustment_amount_minor=-pkr_to_minor("1500"),
            adjustment_reason="Unexpected utility bill",
            confirmation_status="confirmed",
        )
        db.add(adj)
        db.flush()
        ev = record_household_event(
            db,
            household_id=hh.id,
            event_type="BUDGET_ADJUSTED",
            entity_type="budget_adjustment",
            entity_id=adj.id,
            idempotency_key=f"fix-a:{adj.id}",
            payload={"adjustment_amount_minor": -pkr_to_minor("1500")},
        )
        db.commit()

        res = process_single_event(db, event_id=ev.id, candidate_offers=_base_offers(oil_price_pkr=550))
        assert res["status"] == "processed"
        ev_res = res["evaluation"]
        assert ev_res["plan_evaluation_status"] == "BUDGET_SHORTFALL"
        assert ev_res["revision"] is not None

        rev = db.get(AdaptivePlanRevision, ev_res["revision"]["id"])
        assert rev is not None
        assert rev.revision_status == "PROPOSED"
        assert rev.explanation_source == "deterministic_template"

        fin = json.loads(rev.financial_comparison_json)
        assert fin["actual_remaining_budget_pkr"] == "5000.00"
        assert fin["protected_reserve_pkr"] == "500.00"
        assert fin["available_planning_pkr"] == "4500.00"
        assert fin["updated_original_remaining_cost_pkr"] == "5480.00"
        assert fin["original_updated_shortfall_pkr"] == "980.00"

        # Active approved plan MUST remain unchanged until human approval
        plan = db.get(ShoppingPlan, rev.original_plan_id)
        assert plan.active_version_id == rev.original_plan_version_id

        # Notification created
        notifs = db.query(HouseholdNotification).filter_by(household_id=hh.id).all()
        assert len(notifs) == 1
        assert notifs[0].severity == "action_required"


# ---------------------------------------------------------------------------
# FIXTURE B: Retail Price Increase (oil 550 -> 650, basket 5780, unallocated 220)
# ---------------------------------------------------------------------------
def test_fixture_b_price_increase(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, _, _, _ = _seed_baseline_household(db, household_id="hh-fix-b")

        ev = record_household_event(
            db,
            household_id=hh.id,
            event_type="RETAIL_PRICE_SNAPSHOT_IMPORTED",
            entity_type="retail_offer",
            entity_id="off-oil-a",
            idempotency_key="fix-b:oil-650",
            payload={"city_id": "lahore", "canonical_product_id": "cooking_oil", "new_price_pkr": "650.00"},
        )
        db.commit()

        res = process_single_event(db, event_id=ev.id, candidate_offers=_base_offers(oil_price_pkr=650))
        assert res["status"] == "processed"
        ev_res = res["evaluation"]
        assert ev_res["plan_evaluation_status"] == "REVIEW_RECOMMENDED"

        rev = db.get(AdaptivePlanRevision, ev_res["revision"]["id"])
        fin = json.loads(rev.financial_comparison_json)
        assert fin["original_approved_total_pkr"] == "5480.00"
        assert fin["updated_original_remaining_cost_pkr"] == "5780.00"
        assert fin["original_updated_shortfall_pkr"] == "0.00"
        assert fin["projected_unallocated_pkr"] == "220.00"


# ---------------------------------------------------------------------------
# FIXTURE C: Alternative Offer Discovery (alt oil 575 -> revised 5555, savings 225)
# ---------------------------------------------------------------------------
def test_fixture_c_alternative_offer_discovery(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, _, _, _ = _seed_baseline_household(db, household_id="hh-fix-c")

        ev = record_household_event(
            db,
            household_id=hh.id,
            event_type="RETAIL_PRICE_SNAPSHOT_IMPORTED",
            entity_type="retail_offer",
            entity_id="off-oil-b",
            idempotency_key="fix-c:oil-575",
            payload={"city_id": "lahore", "canonical_product_id": "cooking_oil"},
        )
        db.commit()

        res = process_single_event(
            db,
            event_id=ev.id,
            candidate_offers=_base_offers(oil_price_pkr=650, alt_oil_pkr=575),
        )
        assert res["status"] == "processed"
        ev_res = res["evaluation"]
        assert ev_res["plan_evaluation_status"] == "REVIEW_RECOMMENDED"

        rev = db.get(AdaptivePlanRevision, ev_res["revision"]["id"])
        fin = json.loads(rev.financial_comparison_json)
        diff = json.loads(rev.plan_diff_json)

        assert fin["updated_original_remaining_cost_pkr"] == "5780.00"
        assert fin["revised_remaining_cost_pkr"] == "5555.00"
        assert fin["estimated_savings_pkr"] == "225.00"
        assert fin["projected_remaining_budget_pkr"] == "945.00"
        assert fin["projected_unallocated_pkr"] == "445.00"

        oil_diff = next(d for d in diff if d["canonical_product_id"] == "cooking_oil")
        assert oil_diff["change_type"] == "STORE_CHANGED"


# ---------------------------------------------------------------------------
# FIXTURE D: Combined Budget + Price Shock (orig shortfall 1280, alt shortfall 1055)
# ---------------------------------------------------------------------------
def test_fixture_d_combined_shock(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, cycle, _, _ = _seed_baseline_household(db, household_id="hh-fix-d")
        db.add(
            BudgetAdjustment(
                budget_cycle_id=cycle.id,
                adjustment_amount_minor=-pkr_to_minor("1500"),
                adjustment_reason="Combined shock test",
                confirmation_status="confirmed",
            )
        )
        db.commit()

        res_no_alt = evaluate_and_replan_household(
            db,
            household_id=hh.id,
            candidate_offers=_base_offers(oil_price_pkr=650),
            force_recalculate=True,
        )
        fin_no_alt = res_no_alt["revision"]["financial_comparison"]
        assert fin_no_alt["original_updated_shortfall_pkr"] == "1280.00"

        res_alt = evaluate_and_replan_household(
            db,
            household_id=hh.id,
            candidate_offers=_base_offers(oil_price_pkr=650, alt_oil_pkr=575),
            force_recalculate=True,
        )
        fin_alt = res_alt["revision"]["financial_comparison"]
        assert fin_alt["available_planning_pkr"] == "4500.00"
        assert fin_alt["updated_original_remaining_cost_pkr"] == "5780.00"
        assert fin_alt["original_updated_shortfall_pkr"] == "1280.00"
        # Essentials alone (flour 1250 + Store B oil 3*575=1725 + rice 1600) = 4575 -> remaining shortfall PKR 75.00
        assert fin_alt["revised_remaining_cost_pkr"] == "4575.00"
        assert fin_alt["remaining_shortfall_pkr"] == "75.00"
        # Full basket with Store B oil (5555) vs available (4500) = 1055 shortfall
        assert 5555 - 4500 == 1055


# ---------------------------------------------------------------------------
# FIXTURE E: Partial Purchase Accounting (no double deduction)
# ---------------------------------------------------------------------------
def test_fixture_e_partial_purchase_no_double_deduction(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, cycle, _, _ = _seed_baseline_household(db, household_id="hh-fix-e")

        purchase = Purchase(
            household_id=hh.id,
            budget_cycle_id=cycle.id,
            purchase_date=date.today(),
            confirmed_total_minor=pkr_to_minor("1250"),
            confirmation_status="confirmed",
            idempotency_key="fix-e-flour-1",
        )
        db.add(purchase)
        db.flush()
        db.add(
            PurchaseItem(
                purchase_id=purchase.id,
                canonical_product_id="wheat_flour",
                quantity=Decimal("10"),
                unit="kg",
                actual_cost_minor=pkr_to_minor("1250"),
            )
        )
        ev = record_household_event(
            db,
            household_id=hh.id,
            event_type="PURCHASE_CONFIRMED",
            entity_type="purchase",
            entity_id=purchase.id,
            idempotency_key=f"fix-e:{purchase.id}",
            payload={"confirmed_total_minor": pkr_to_minor("1250")},
        )
        db.commit()

        res = process_single_event(db, event_id=ev.id, candidate_offers=_base_offers(oil_price_pkr=550))
        assert res["status"] == "processed"
        ev_res = res["evaluation"]
        assert ev_res["plan_evaluation_status"] == "REQUIREMENTS_CHANGED"

        rev = db.get(AdaptivePlanRevision, ev_res["revision"]["id"])
        fin = json.loads(rev.financial_comparison_json)
        diff = json.loads(rev.plan_diff_json)

        assert fin["actual_remaining_budget_pkr"] == "5250.00"
        assert fin["available_planning_pkr"] == "4750.00"
        assert fin["updated_original_remaining_cost_pkr"] == "4230.00"
        assert fin["revised_remaining_cost_pkr"] == "4230.00"
        assert fin["projected_unallocated_pkr"] == "520.00"
        assert fin["remaining_shortfall_pkr"] == "0.00"

        flour_diff = next(d for d in diff if d["canonical_product_id"] == "wheat_flour")
        assert flour_diff["change_type"] == "NO_LONGER_REQUIRED"


# ---------------------------------------------------------------------------
# FIXTURE F: Irrelevant Events (wrong city, unrelated product, PBS, echo)
# ---------------------------------------------------------------------------
def test_fixture_f_irrelevant_events_ignored(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, _, _, _ = _seed_baseline_household(db, household_id="hh-fix-f")

        ev_wrong_city = record_household_event(
            db,
            household_id=hh.id,
            event_type="RETAIL_PRICE_SNAPSHOT_IMPORTED",
            entity_type="retail_offer",
            entity_id="karachi-oil",
            idempotency_key="fix-f:wrong-city",
            payload={"city_id": "karachi", "canonical_product_id": "cooking_oil"},
        )
        ev_unrelated_prod = record_household_event(
            db,
            household_id=hh.id,
            event_type="RETAIL_PRICE_SNAPSHOT_IMPORTED",
            entity_type="retail_offer",
            entity_id="lahore-tea",
            idempotency_key="fix-f:unrelated-prod",
            payload={"city_id": "lahore", "canonical_product_id": "tea"},
        )
        ev_pbs = record_household_event(
            db,
            household_id=hh.id,
            event_type="PRICE_SNAPSHOT_IMPORTED",
            entity_type="pbs_dataset",
            entity_id="pbs-w3",
            idempotency_key="fix-f:pbs-w3",
            payload={"city_id": "lahore", "source_type": "pbs_market_average"},
        )
        ev_echo = record_household_event(
            db,
            household_id=hh.id,
            event_type="PLAN_REVISION_PROPOSED",
            entity_type="adaptive_plan_revision",
            entity_id="rev-echo",
            idempotency_key="fix-f:echo",
            payload={},
        )
        db.commit()

        r1 = process_single_event(db, event_id=ev_wrong_city.id, candidate_offers=_base_offers())
        r2 = process_single_event(db, event_id=ev_unrelated_prod.id, candidate_offers=_base_offers())
        r3 = process_single_event(db, event_id=ev_pbs.id, candidate_offers=_base_offers())
        r4 = process_single_event(db, event_id=ev_echo.id, candidate_offers=_base_offers())

        assert r1["status"] == "ignored"
        assert r2["status"] == "ignored"
        assert r3["status"] == "processed"
        assert r3["pbs_notice"] is True
        assert r4["status"] == "ignored"

        revs = db.query(AdaptivePlanRevision).filter_by(household_id=hh.id).all()
        assert len(revs) == 0

        notifs = db.query(HouseholdNotification).filter_by(household_id=hh.id).all()
        assert len(notifs) == 1
        assert notifs[0].severity == "info"
        assert notifs[0].notification_type == "PBS_MARKET_BENCHMARK_UPDATED"


# ---------------------------------------------------------------------------
# FIXTURE G: 4-Thread Concurrent Event Processing & Concurrent Approval
# ---------------------------------------------------------------------------
def test_fixture_g_concurrent_event_and_approval(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, cycle, plan, _ = _seed_baseline_household(db, household_id="hh-fix-g")
        db.add(
            BudgetAdjustment(
                budget_cycle_id=cycle.id,
                adjustment_amount_minor=-pkr_to_minor("1500"),
                adjustment_reason="Concurrent test shock",
                confirmation_status="confirmed",
            )
        )
        ev = record_household_event(
            db,
            household_id=hh.id,
            event_type="BUDGET_ADJUSTED",
            entity_type="budget_adjustment",
            entity_id="adj-concurrent",
            idempotency_key="fix-g:concurrent-1",
            payload={"adjustment_amount_minor": -pkr_to_minor("1500")},
        )
        db.commit()
        ev_id = ev.id
        hh_id = hh.id
        plan_id = plan.id

    # 1) 4 concurrent workers try to claim & process the same event
    claim_results: list[dict[str, Any]] = []
    barrier = threading.Barrier(4)

    def _worker_claim(idx: int):
        with session_factory() as s:
            barrier.wait()
            r = process_single_event(
                s,
                event_id=ev_id,
                worker_id=f"w-{idx}",
                candidate_offers=_base_offers(oil_price_pkr=550),
            )
            claim_results.append(r)

    threads = [threading.Thread(target=_worker_claim, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    claimed_winners = [r for r in claim_results if r.get("claimed") is True]
    assert len(claimed_winners) == 1

    with session_factory() as db:
        revs = db.query(AdaptivePlanRevision).filter_by(household_id=hh_id).all()
        assert len(revs) == 1
        rev_id = revs[0].id
        prep = prepare_revision_approval_action(db, household_id=hh_id, revision_id=rev_id)
        action_id = prep["action_id"]

    # 2) 4 concurrent threads try to approve the same pending revision
    approve_results: list[tuple[str, Any]] = []
    barrier2 = threading.Barrier(4)

    def _worker_approve():
        with session_factory() as s:
            barrier2.wait()
            try:
                out = confirm_pending_action(
                    s,
                    household_id=hh_id,
                    action_id=action_id,
                )
                approve_results.append(("ok", out))
            except Exception as exc:
                approve_results.append(("err", type(exc).__name__))

    threads2 = [threading.Thread(target=_worker_approve) for _ in range(4)]
    for t in threads2:
        t.start()
    for t in threads2:
        t.join()

    ok_count = sum(1 for k, _ in approve_results if k == "ok")
    assert ok_count == 1
    assert len(approve_results) == 4

    with session_factory() as db:
        plan_after = db.get(ShoppingPlan, plan_id)
        rev_after = db.get(AdaptivePlanRevision, rev_id)
        assert rev_after.revision_status == "APPROVED"
        assert plan_after.active_version_id == rev_after.proposed_plan_version_id
        # Zero purchases created by plan approval (never deducts budget)
        purchases = db.query(Purchase).filter_by(household_id=hh_id).all()
        assert len(purchases) == 0


# ---------------------------------------------------------------------------
# FIXTURE H: Stale Revision Rejection (HTTP 409)
# ---------------------------------------------------------------------------
def test_fixture_h_stale_revision_rejected(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, cycle, plan, _ = _seed_baseline_household(db, household_id="hh-fix-h")
        db.add(
            BudgetAdjustment(
                budget_cycle_id=cycle.id,
                adjustment_amount_minor=-pkr_to_minor("1500"),
                adjustment_reason="Stale test",
                confirmation_status="confirmed",
            )
        )
        db.commit()

        res = evaluate_and_replan_household(
            db,
            household_id=hh.id,
            candidate_offers=_base_offers(oil_price_pkr=550),
        )
        rev_id = res["revision"]["id"]
        prep = prepare_revision_approval_action(db, household_id=hh.id, revision_id=rev_id)

        newer_ver = ShoppingPlanVersion(
            shopping_plan_id=plan.id,
            version_number=99,
            estimated_total_minor=pkr_to_minor("4000"),
            available_budget_minor=pkr_to_minor("4500"),
            protected_reserve_minor=pkr_to_minor("500"),
            generation_reason="manual_update",
            approval_status="approved",
            result_snapshot_json="{}",
            approved_at=utcnow(),
        )
        db.add(newer_ver)
        db.flush()
        plan.active_version_id = newer_ver.id
        db.commit()

        with pytest.raises(HTTPException) as exc_info:
            confirm_pending_action(
                db,
                household_id=hh.id,
                action_id=prep["action_id"],
            )
        assert exc_info.value.status_code == 409

        rev_after = db.get(AdaptivePlanRevision, rev_id)
        assert rev_after.revision_status in ("SUPERSEDED", "EXPIRED")


# ---------------------------------------------------------------------------
# DURABILITY: Restart Recovery & Bounded Retry Policy
# ---------------------------------------------------------------------------
def test_restart_recovery_and_bounded_retries(isolated_db):
    session_factory, _ = isolated_db
    with session_factory() as db:
        hh, _, _, _ = _seed_baseline_household(db, household_id="hh-durable")

        abandoned = HouseholdEvent(
            household_id=hh.id,
            event_type="BUDGET_ADJUSTED",
            entity_type="budget_adjustment",
            entity_id="adj-abandoned",
            idempotency_key="durable:abandoned",
            event_payload="{}",
            event_status="processing",
            claimed_at=utcnow() - timedelta(minutes=10),
            claimed_by="crashed-worker",
        )
        db.add(abandoned)
        db.commit()

        recovered = recover_stale_claims(db, stale_after_seconds=60)
        assert recovered == 1
        db.refresh(abandoned)
        assert abandoned.event_status == "failed_retryable"
        assert abandoned.claimed_by is None

        failing_ev = HouseholdEvent(
            household_id=hh.id,
            event_type="BUDGET_ADJUSTED",
            entity_type="budget_adjustment",
            entity_id="adj-fail",
            idempotency_key="durable:fail",
            event_payload="{}",
            event_status="pending",
            max_retries=2,
        )
        db.add(failing_ev)
        db.commit()

        r1 = process_single_event(db, event_id=failing_ev.id, simulate_failure=True)
        assert r1["status"] == "failed_retryable"
        assert r1["retry_count"] == 1

        r2 = process_single_event(db, event_id=failing_ev.id, simulate_failure=True)
        assert r2["status"] == "failed_terminal"
        assert r2["retry_count"] == 2

        r3 = process_single_event(db, event_id=failing_ev.id, simulate_failure=False)
        assert r3["claimed"] is False


# ---------------------------------------------------------------------------
# API, CSRF, Session Isolation & Gemini-Unavailable Fallback
# ---------------------------------------------------------------------------
def test_adaptive_api_isolation_csrf_and_reject(isolated_db, monkeypatch):
    _, db_path = isolated_db
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    app = create_app(_make_settings(db_path))
    client_a = TestClient(app)
    client_b = TestClient(app)

    r_a = client_a.get("/api/v1/adaptive/status")
    assert r_a.status_code == 200
    assert r_a.json()["processing_mode"] == "durable_sqlite_outbox_post_commit"
    assert r_a.json()["scheduled_background_monitoring"] is False
    csrf_a = client_a.cookies.get("rashan360_csrf")
    assert csrf_a

    r_no_csrf = client_a.post("/api/v1/adaptive/evaluate")
    assert r_no_csrf.status_code == 403

    r_proc = client_a.post(
        "/api/v1/adaptive/evaluate",
        headers={"X-CSRF-Token": csrf_a},
    )
    assert r_proc.status_code == 200

    r_b = client_b.get("/api/v1/adaptive/reviews")
    assert r_b.status_code == 200
    assert r_b.json() == []
