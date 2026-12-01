"""Phase 7 comprehensive Rashan Rescue tests: budget, reserve, pantry, Sections 27-31 fixtures, approval, purchase accounting, and security."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.ingestion.retailers.registry import seed_verified_retailer_directory
from app.main import create_app
from app.models.planning import ShoppingPlanVersion
from app.optimization.models import CandidateOffer
from app.optimization.rescue.models import (
    BudgetInput,
    PantryItemInput,
    RescueOptimizeRequest,
    RescueRequirementInput,
    ReserveConfig,
)
from app.services.rashan_rescue_service import (
    calculate_daily_allowance,
    calculate_net_requirements,
    calculate_remaining_budget,
    get_active_shopping_plan,
    get_household_state,
    optimize_grocery_basket,
    record_confirmed_purchase,
    save_confirmed_plan,
)
from app.services.seed import seed_reference_data

TODAY = date(2026, 12, 1)
RESET = date(2026, 12, 13)  # 12 days remaining


def _synthetic_offer(pid: str, pkr: int, pqty: str, punit: str, nqty: str, nunit: str) -> CandidateOffer:
    nq = Decimal(nqty)
    return CandidateOffer(
        observation_id=f"obs_{pid}_{pkr}",
        store_key="store_main",
        store_name="Synthetic Test Mart",
        retailer_name="Synthetic Test Mart",
        city_id="lahore",
        canonical_product_id=pid,
        original_product_name=f"{pid} {pqty}{punit}",
        price_kind="RETAILER_ADVERTISED",
        amount_minor=pkr * 100,
        package_quantity=Decimal(pqty),
        package_unit=punit,
        normalized_quantity=nq,
        normalized_unit=nunit,
        normalized_unit_price=(Decimal(pkr) / nq).quantize(Decimal("0.0001")),
        observation_date=TODAY,
        availability_status="available",
        location_scope="BRANCH_VERIFIED",
        source_reference=f"synth:{pid}",
    )


def _section27_offers(tea_pkr: int | None = None) -> list[CandidateOffer]:
    offers = [
        _synthetic_offer("wheat_flour", 1250, "10", "kg", "10", "kg"),
        _synthetic_offer("basmati_rice", 300, "1", "kg", "1", "kg"),
        _synthetic_offer("cooking_oil", 550, "1", "L", "1", "L"),
        _synthetic_offer("white_sugar", 170, "1", "kg", "1", "kg"),
        _synthetic_offer("lentils", 320, "1", "kg", "1", "kg"),
        _synthetic_offer("eggs", 300, "12", "unit", "12", "unit"),
    ]
    if tea_pkr is not None:
        offers.append(_synthetic_offer("tea", tea_pkr, "1", "kg", "1", "kg"))
    return offers


def _section27_requirements(include_optional_tea: bool = False) -> list[RescueRequirementInput]:
    reqs = [
        RescueRequirementInput(product_id="wheat_flour", target_quantity=Decimal("15"), unit="kg", priority="ESSENTIAL", priority_order=1),
        RescueRequirementInput(product_id="basmati_rice", target_quantity=Decimal("5"), unit="kg", priority="ESSENTIAL", priority_order=2),
        RescueRequirementInput(product_id="cooking_oil", target_quantity=Decimal("4"), unit="L", priority="ESSENTIAL", priority_order=3),
        RescueRequirementInput(product_id="white_sugar", target_quantity=Decimal("2"), unit="kg", priority="ESSENTIAL", priority_order=4),
        RescueRequirementInput(product_id="lentils", target_quantity=Decimal("3"), unit="kg", priority="ESSENTIAL", priority_order=5),
        RescueRequirementInput(product_id="eggs", target_quantity=Decimal("24"), unit="unit", priority="ESSENTIAL", priority_order=6),
    ]
    if include_optional_tea:
        reqs.append(
            RescueRequirementInput(product_id="tea", target_quantity=Decimal("1"), unit="kg", priority="OPTIONAL", priority_order=7)
        )
    return reqs


def _section27_pantry() -> list[PantryItemInput]:
    return [
        PantryItemInput(product_id="wheat_flour", available_quantity=Decimal("5"), unit="kg"),
        PantryItemInput(product_id="basmati_rice", available_quantity=Decimal("2"), unit="kg"),
        PantryItemInput(product_id="cooking_oil", available_quantity=Decimal("1"), unit="L"),
        PantryItemInput(product_id="white_sugar", available_quantity=Decimal("0.5"), unit="kg"),
        PantryItemInput(product_id="lentils", available_quantity=Decimal("1"), unit="kg"),
        PantryItemInput(product_id="eggs", available_quantity=Decimal("0"), unit="unit"),
    ]


# 1. BUDGET, SALARY-CYCLE & RESERVE TESTS
def test_budget_salary_cycle_reserve_and_edge_cases():
    b_in = BudgetInput(
        allocated_budget_minor=2_500_000,
        opening_spending_minor=1_850_000,
        reset_date=RESET,
        reserve=ReserveConfig(mode="fixed_pkr", fixed_minor=50_000),
    )
    snap = calculate_remaining_budget(b_in, reference_date=TODAY)
    assert snap.remaining_budget_minor == 650_000
    assert snap.protected_reserve_minor == 50_000
    assert snap.available_planning_minor == 600_000
    assert snap.days_remaining == 12
    assert snap.daily_allowance_pkr == "541.67"
    assert snap.daily_spendable_pkr == "500.00"

    # Daily allowance helper
    da = calculate_daily_allowance(b_in, reference_date=TODAY)
    assert da["daily_allowance_pkr"] == "541.67"
    assert da["daily_spendable_pkr"] == "500.00"

    # Negative remaining balance preserved without clamping + zero days safe
    neg = calculate_remaining_budget(
        BudgetInput(allocated_budget_minor=1_000_000, opening_spending_minor=1_200_000, reset_date=TODAY),
        reference_date=TODAY,
    )
    assert neg.remaining_budget_minor == -200_000
    assert neg.is_overspent is True
    assert neg.max_affordable_new_spending_minor == 0
    assert neg.daily_allowance_minor is None

    # Percentage reserve (10% of remaining 6500 = 650)
    pct_snap = calculate_remaining_budget(
        BudgetInput(
            allocated_budget_minor=2_500_000,
            opening_spending_minor=1_850_000,
            reset_date=RESET,
            reserve=ReserveConfig(mode="percentage", percentage=Decimal("10")),
        ),
        reference_date=TODAY,
    )
    assert pct_snap.protected_reserve_minor == 65_000


# 2. PANTRY ALLOCATION: PRIORITY, NON-DUPLICATION & EXPIRY
def test_pantry_allocation_expiry_and_no_double_counting():
    reqs = [
        RescueRequirementInput(product_id="white_sugar", target_quantity=Decimal("2"), unit="kg", priority="ESSENTIAL", priority_order=1),
        RescueRequirementInput(product_id="white_sugar", target_quantity=Decimal("2"), unit="kg", priority="OPTIONAL", priority_order=2),
    ]
    pantry = [
        PantryItemInput(product_id="white_sugar", available_quantity=Decimal("2.5"), unit="kg", expiry_date=TODAY + timedelta(days=30)),
        PantryItemInput(product_id="white_sugar", available_quantity=Decimal("5"), unit="kg", expiry_date=TODAY - timedelta(days=1)),  # expired!
    ]
    net, warnings = calculate_net_requirements(reqs, pantry, reference_date=TODAY)
    assert any("expired" in w.lower() for w in warnings)
    # Essential gets 2.0 kg (net 0), Optional gets remaining 0.5 kg (net 1.5 kg) — zero double counting!
    assert net[0].pantry_allocated_normalized == Decimal("2.0000")
    assert net[0].net_target_quantity == Decimal("0.0000")
    assert net[1].pantry_allocated_normalized == Decimal("0.5000")
    assert net[1].net_target_quantity == Decimal("1.5000")


# 3. SECTION 27 SYNTHETIC FIXTURE + SECTION 28 OPTIONAL + SECTION 29 SHORTFALL
def test_section27_28_29_rescue_fixtures():
    base_req = RescueOptimizeRequest(
        city_id="lahore",
        household_size=5,
        budget=BudgetInput(
            allocated_budget_minor=2_500_000,
            opening_spending_minor=1_850_000,
            reset_date=RESET,
            reserve=ReserveConfig(mode="fixed_pkr", fixed_minor=50_000),
        ),
        pantry=_section27_pantry(),
        requirements=_section27_requirements(include_optional_tea=False),
        maximum_stores=2,
        shopping_method="IN_STORE",
        default_travel_cost_minor=10_000,  # PKR 100
    )

    # Section 27: Essential basket
    res27 = optimize_grocery_basket(base_req, candidate_offers=_section27_offers(), reference_date=TODAY)
    assert res27.affordability_status == "AFFORDABLE"
    assert res27.completeness_status == "COMPLETE_TARGETS"
    assert res27.essential_coverage_pct == Decimal("100.00")
    assert res27.recommended_basket is not None
    assert res27.recommended_basket.product_subtotal_minor == 538_000  # PKR 5,380
    assert res27.recommended_basket.estimated_total_minor == 548_000  # PKR 5,480
    assert res27.cash_flow.actual_remaining_budget_minor == 650_000  # Untouched PKR 6,500
    assert res27.cash_flow.projected_remaining_budget_minor == 102_000  # PKR 1,020
    assert res27.cash_flow.protected_reserve_minor == 50_000  # PKR 500
    assert res27.cash_flow.projected_unallocated_balance_minor == 52_000  # PKR 520
    assert res27.recommended_basket.total_excess_units_by_dim.get("kg") == "0.5"

    # Section 28A: Optional tea @ PKR 450 -> Included! Total PKR 5,930, Unallocated PKR 70
    req28a = base_req.model_copy(update={"requirements": _section27_requirements(include_optional_tea=True)})
    res28a = optimize_grocery_basket(req28a, candidate_offers=_section27_offers(tea_pkr=450), reference_date=TODAY)
    assert res28a.recommended_basket is not None
    assert res28a.recommended_basket.estimated_total_minor == 593_000
    assert res28a.cash_flow.projected_unallocated_balance_minor == 7_000  # PKR 70
    assert res28a.deferred_requirements == []

    # Section 28B: Optional tea @ PKR 600 -> Deferred! Essentials stay PKR 5,480
    res28b = optimize_grocery_basket(req28a, candidate_offers=_section27_offers(tea_pkr=600), reference_date=TODAY)
    assert res28b.recommended_basket is not None
    assert res28b.recommended_basket.estimated_total_minor == 548_000
    assert res28b.deferred_requirements == ["tea"]
    assert res28b.essential_coverage_pct == Decimal("100.00")

    # Section 29: Shortfall test — Remaining PKR 5,000, Reserve PKR 500 -> Available PKR 4,500 vs Essential PKR 5,480
    req29 = base_req.model_copy(
        update={
            "budget": BudgetInput(
                allocated_budget_minor=2_500_000,
                opening_spending_minor=2_000_000,  # Remaining PKR 5,000
                reset_date=RESET,
                reserve=ReserveConfig(mode="fixed_pkr", fixed_minor=50_000),  # Available PKR 4,500
            )
        }
    )
    res29 = optimize_grocery_basket(req29, candidate_offers=_section27_offers(), reference_date=TODAY)
    assert res29.affordability_status == "UNAFFORDABLE"
    assert res29.shortfall.has_shortfall is True
    assert res29.shortfall.shortfall_type == "BUDGET_SHORTFALL"
    assert res29.shortfall.estimated_shortfall_minor == 98_000  # PKR 980
    assert res29.shortfall.shortfall_after_reserve_release_minor == 48_000  # PKR 480
    # Reserve must remain protected (NOT auto-released) and hypothetical scenario offered
    assert res29.budget_snapshot.protected_reserve_minor == 50_000
    assert any(sc.uses_reserve_release and sc.requires_explicit_approval for sc in res29.scenarios)


# 4. SECTION 30 PURCHASE ACCOUNTING, APPROVAL IMMUTABILITY, PLANNER API & SESSION ISOLATION
def test_section30_purchase_accounting_api_and_security(tmp_path):
    db_file = tmp_path / "phase7_api.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(engine)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as db:
        seed_reference_data(db)
        seed_verified_retailer_directory(db)

    app = create_app(Settings(database_url=db_url, app_env="test"))
    client_a = TestClient(app)
    r_hh = client_a.get("/api/v1/household")
    headers_a = {"X-CSRF-Token": r_hh.cookies["rashan360_csrf"]}

    # Create active budget cycle: PKR 25,000 allocated, PKR 18,500 opening -> PKR 6,500 remaining
    b_res = client_a.post(
        "/api/v1/budget",
        json={
            "reset_date": RESET.isoformat(),
            "allocated_budget_minor": 2_500_000,
            "opening_spending_minor": 1_850_000,
        },
        headers=headers_a,
    )
    assert b_res.status_code == 201
    assert b_res.json()["remaining_budget_minor"] == 650_000

    # Confirm a private Kiryana quotation with our Section 27 offers so DB has authentic-format eligible offers
    q_res = client_a.post(
        "/api/v1/quotations",
        json={
            "shop_label": "Neighborhood Kiryana",
            "city_id": "lahore",
            "quotation_date": TODAY.isoformat(),
            "items": [
                {"original_product_name": "Wheat Flour", "canonical_product_id": "wheat_flour", "quantity": 10, "unit": "kg", "quoted_price_minor": 125_000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "Basmati Rice", "canonical_product_id": "basmati_rice", "quantity": 1, "unit": "kg", "quoted_price_minor": 30_000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "Cooking Oil", "canonical_product_id": "cooking_oil", "quantity": 1, "unit": "L", "quoted_price_minor": 55_000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "White Sugar", "canonical_product_id": "white_sugar", "quantity": 1, "unit": "kg", "quoted_price_minor": 17_000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "Lentils", "canonical_product_id": "lentils", "quantity": 1, "unit": "kg", "quoted_price_minor": 32_000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "Eggs", "canonical_product_id": "eggs", "quantity": 12, "unit": "unit", "quoted_price_minor": 30_000, "price_basis": "TOTAL_FOR_QUANTITY"},
            ],
        },
        headers=headers_a,
    )
    assert q_res.status_code == 201
    assert client_a.post(f"/api/v1/quotations/{q_res.json()['id']}/confirm", headers=headers_a).status_code == 200

    # Propose plan via /api/v1/planner/optimize -> PKR 5,480; actual remaining stays PKR 6,500!
    opt_res = client_a.post(
        "/api/v1/planner/optimize",
        json={
            "city_id": "lahore",
            "household_size": 5,
            "budget": {
                "allocated_budget_minor": 2_500_000,
                "opening_spending_minor": 1_850_000,
                "reset_date": RESET.isoformat(),
                "reserve": {"mode": "fixed_pkr", "fixed_minor": 50_000, "percentage": 0},
            },
            "pantry": [p.model_dump(mode="json") for p in _section27_pantry()],
            "requirements": [r.model_dump(mode="json") for r in _section27_requirements()],
            "maximum_stores": 2,
            "shopping_method": "IN_STORE",
            "default_travel_cost_minor": 10_000,
        },
        headers=headers_a,
    )
    assert opt_res.status_code == 201
    plan_id = opt_res.json()["plan_id"]
    version_id = opt_res.json()["plan_version_id"]
    assert opt_res.json()["recommended_basket"]["estimated_total_minor"] == 548_000
    assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 650_000

    # Approve plan -> actual remaining STILL PKR 6,500!
    conf_res = client_a.post(
        f"/api/v1/planner/{plan_id}/confirm",
        json={"expected_version_id": version_id},
        headers=headers_a,
    )
    assert conf_res.status_code == 200
    assert conf_res.json()["approval_status"] == "approved"
    assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 650_000

    # Confirm actual purchase PKR 5,500 -> actual remaining drops to PKR 1,000!
    p1 = client_a.post(
        "/api/v1/purchases",
        json={"confirmed_total_minor": 550_000, "idempotency_key": "purch-sec30-1"},
        headers=headers_a,
    )
    assert p1.status_code == 201
    assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 100_000  # PKR 1,000

    # Replay same purchase with same idempotency key -> remains PKR 1,000!
    p2 = client_a.post(
        "/api/v1/purchases",
        json={"confirmed_total_minor": 550_000, "idempotency_key": "purch-sec30-1"},
        headers=headers_a,
    )
    assert p2.status_code in {200, 201}
    assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 100_000

    # Conflicting reuse of same idempotency key with DIFFERENT amount MUST return 409 Conflict!
    p_conflict = client_a.post(
        "/api/v1/purchases",
        json={"confirmed_total_minor": 560_000, "idempotency_key": "purch-sec30-1"},
        headers=headers_a,
    )
    assert p_conflict.status_code == 409

    # Stale proposal validation (mismatched expected_version_id -> 409 Conflict)
    stale_conf = client_a.post(
        f"/api/v1/planner/{plan_id}/confirm",
        json={"expected_version_id": "stale-version-id"},
        headers=headers_a,
    )
    assert stale_conf.status_code == 409

    # Partial purchase does NOT auto-complete the approved plan
    p_partial = client_a.post(
        "/api/v1/purchases",
        json={"confirmed_total_minor": 50_000, "idempotency_key": "purch-partial-2"},
        headers=headers_a,
    )
    assert p_partial.status_code == 201
    assert client_a.get("/api/v1/budget").json()["remaining_budget_minor"] == 50_000
    assert client_a.get(f"/api/v1/planner/{plan_id}").json()["plan_status"] == "approved"

    # Approved plan's original estimated cost remains immutable at PKR 5,480!
    saved_plan = client_a.get(f"/api/v1/planner/{plan_id}").json()
    assert saved_plan["recommended_basket"]["estimated_total_minor"] == 548_000

    # Oversized optimization request (>40 items -> 422)
    oversized = client_a.post(
        "/api/v1/planner/optimize",
        json={
            "city_id": "lahore",
            "budget": {"allocated_budget_minor": 2_500_000},
            "requirements": [
                {"product_id": "white_sugar", "target_quantity": 1, "unit": "kg", "priority": "ESSENTIAL"}
            ] * 41,
        },
        headers=headers_a,
    )
    assert oversized.status_code == 422

    # Shopping list & history & state endpoints work
    assert client_a.post(f"/api/v1/planner/{plan_id}/shopping-list", headers=headers_a).status_code == 200
    assert len(client_a.get("/api/v1/planner/history").json()) == 1
    assert client_a.get("/api/v1/planner/state").json()["active_plan"]["plan_id"] == plan_id

    # Session B isolation + CSRF check
    client_b = TestClient(app)
    client_b.get("/api/v1/household")
    assert client_b.get(f"/api/v1/planner/{plan_id}").status_code == 404
    assert client_b.get("/api/v1/planner/history").json() == []
    assert client_a.post(f"/api/v1/planner/{plan_id}/confirm").status_code == 403
    engine.dispose()
