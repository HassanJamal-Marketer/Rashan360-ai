"""Phase 6 comprehensive MartCompare tests: package DP, 4-product fixture, exhaustive cross-check, edge cases, agent tools, security, and APIs."""

from __future__ import annotations

import itertools
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.ingestion.retailers.registry import seed_verified_retailer_directory
from app.main import create_app
from app.optimization.models import (
    BasketComparisonRequest,
    BasketItemRequest,
    CandidateOffer,
    CoverageMetrics,
    ProductComparisonRequest,
    StoreCostAssumption,
    StrategyResult,
)
from app.optimization.savings_calculator import SavingsCalculator
from app.services.martcompare_service import (
    calculate_package_requirements,
    compare_baskets,
    compare_products,
    evaluate_offer_eligibility,
    generate_shopping_list,
    get_comparison_explanation,
)
from app.services.seed import seed_reference_data

TODAY = date(2026, 11, 30)


def _offer(
    obs_id: str,
    store_key: str,
    store_name: str,
    product_id: str,
    price_pkr: int,
    pkg_qty: str,
    pkg_unit: str,
    norm_qty: str,
    norm_unit: str,
    *,
    city_id: str = "lahore",
    brand: str | None = None,
    price_kind: str = "RETAILER_ADVERTISED",
    availability: str = "available",
    location_scope: str = "BRANCH_VERIFIED",
    obs_date: date = TODAY,
    validity_start: date | None = None,
    validity_end: date | None = None,
    is_membership_only: bool = False,
    is_coupon_dependent: bool = False,
    minimum_quantity: Decimal | None = None,
    is_variable_weight: bool = False,
    is_private: bool = False,
    quotation_confirmed: bool = True,
    store_delivery_fee_minor: int | None = None,
    store_minimum_order_minor: int | None = None,
    store_free_delivery_threshold_minor: int | None = None,
) -> CandidateOffer:
    amt = price_pkr * 100
    nq = Decimal(norm_qty)
    return CandidateOffer(
        observation_id=obs_id,
        store_key=store_key,
        store_name=store_name,
        retailer_name=store_name,
        city_id=city_id,
        canonical_product_id=product_id,
        original_product_name=f"{brand or ''} {product_id} {pkg_qty}{pkg_unit}".strip(),
        brand_name=brand,
        price_kind=price_kind,
        amount_minor=amt,
        package_quantity=Decimal(pkg_qty),
        package_unit=pkg_unit,
        normalized_quantity=nq,
        normalized_unit=norm_unit,
        normalized_unit_price=(Decimal(price_pkr) / nq).quantize(Decimal("0.0001")),
        is_variable_weight=is_variable_weight,
        observation_date=obs_date,
        validity_start=validity_start,
        validity_end=validity_end,
        availability_status=availability,
        location_scope=location_scope,
        is_membership_only=is_membership_only,
        is_coupon_dependent=is_coupon_dependent,
        minimum_quantity=minimum_quantity,
        source_reference=f"ref:{obs_id}",
        is_private_quotation=is_private,
        quotation_confirmed=quotation_confirmed,
        store_delivery_fee_minor=store_delivery_fee_minor,
        store_minimum_order_minor=store_minimum_order_minor,
        store_free_delivery_threshold_minor=store_free_delivery_threshold_minor,
    )


# 1. PACKAGE & MIXED-PACKAGE TESTS (Cases A, B, and exhaustive check)
def test_package_calculator_exact_and_mixed_dp():
    # Example A: 2 kg sugar from 500 g @ PKR 90 -> 4 pkgs, 2 kg, 0 excess, PKR 360
    p_500 = _offer("o1", "s1", "Store 1", "white_sugar", 90, "500", "g", "0.5", "kg")
    plan_a = calculate_package_requirements([p_500], Decimal("2"), "kg")
    assert plan_a.allocations[0].package_count == 4
    assert plan_a.purchased_quantity == Decimal("2.0000")
    assert plan_a.excess_quantity == Decimal("0.0000")
    assert plan_a.total_cost_minor == 36_000

    # Case A: 3 kg rice from 2 kg @ PKR 500 -> 2 pkgs, 4 kg, 1 kg excess, PKR 1000
    r_2kg = _offer("o2", "s1", "Store 1", "basmati_rice", 500, "2", "kg", "2", "kg")
    plan_rice = calculate_package_requirements([r_2kg], Decimal("3"), "kg")
    assert plan_rice.allocations[0].package_count == 2
    assert plan_rice.purchased_quantity == Decimal("4.0000")
    assert plan_rice.excess_quantity == Decimal("1.0000")
    assert plan_rice.total_cost_minor == 100_000

    # Example C: 1.5 L cooking oil from 1 L @ PKR 550 -> 2 pkgs, 2 L, 0.5 L excess, PKR 1100
    oil_1l = _offer("o3", "s1", "Store 1", "cooking_oil", 550, "1", "L", "1", "L")
    plan_oil = calculate_package_requirements([oil_1l], Decimal("1.5"), "L")
    assert plan_oil.allocations[0].package_count == 2
    assert plan_oil.purchased_quantity == Decimal("2.0000")
    assert plan_oil.excess_quantity == Decimal("0.5000")
    assert plan_oil.total_cost_minor == 110_000

    # Case B: 3 kg sugar from {1kg @ 180, 2kg @ 330, 5kg @ 800} -> 1x2kg + 1x1kg = PKR 510
    s1 = _offer("s1kg", "s1", "Store 1", "white_sugar", 180, "1", "kg", "1", "kg")
    s2 = _offer("s2kg", "s1", "Store 1", "white_sugar", 330, "2", "kg", "2", "kg")
    s5 = _offer("s5kg", "s1", "Store 1", "white_sugar", 800, "5", "kg", "5", "kg")
    plan_mix = calculate_package_requirements([s1, s2, s5], Decimal("3"), "kg")
    assert plan_mix.total_cost_minor == 51_000
    assert plan_mix.is_mixed_packages is True
    assert plan_mix.excess_quantity == Decimal("0.0000")
    assert plan_mix.solver_status == "OPTIMAL"

    # Independent exhaustive verification over all (c1, c2, c5) covering >= 3 kg
    brute_best = min(
        c1 * 18_000 + c2 * 33_000 + c5 * 80_000
        for c1 in range(4)
        for c2 in range(3)
        for c5 in range(2)
        if c1 * 1 + c2 * 2 + c5 * 5 >= 3
    )
    assert plan_mix.total_cost_minor == brute_best == 51_000


# 2. DETERMINISTIC 4-PRODUCT END-TO-END FIXTURE + INDEPENDENT EXHAUSTIVE CROSS-CHECK
def test_four_product_fixture_and_exhaustive_optimality():
    fixture_offers = [
        # Store A
        _offer("a_sug", "store_a", "Store A", "white_sugar", 175, "1", "kg", "1", "kg"),
        _offer("a_flr", "store_a", "Store A", "wheat_flour", 1300, "10", "kg", "10", "kg"),
        _offer("a_oil", "store_a", "Store A", "cooking_oil", 570, "1", "L", "1", "L"),
        _offer("a_egg", "store_a", "Store A", "eggs", 310, "1", "dozen", "12", "unit"),
        # Store B
        _offer("b_sug", "store_b", "Store B", "white_sugar", 165, "1", "kg", "1", "kg"),
        _offer("b_flr", "store_b", "Store B", "wheat_flour", 1400, "10", "kg", "10", "kg"),
        _offer("b_oil", "store_b", "Store B", "cooking_oil", 540, "1", "L", "1", "L"),
        _offer("b_egg", "store_b", "Store B", "eggs", 320, "1", "dozen", "12", "unit"),
        # Private Kiryana
        _offer("k_sug", "kiryana", "Private Kiryana", "white_sugar", 170, "1", "kg", "1", "kg", price_kind="USER_REPORTED_QUOTATION", is_private=True),
        _offer("k_flr", "kiryana", "Private Kiryana", "wheat_flour", 1250, "10", "kg", "10", "kg", price_kind="USER_REPORTED_QUOTATION", is_private=True),
        _offer("k_oil", "kiryana", "Private Kiryana", "cooking_oil", 550, "1", "L", "1", "L", price_kind="USER_REPORTED_QUOTATION", is_private=True),
        _offer("k_egg", "kiryana", "Private Kiryana", "eggs", 300, "1", "dozen", "12", "unit", price_kind="USER_REPORTED_QUOTATION", is_private=True),
    ]

    items = [
        BasketItemRequest(product_id="white_sugar", quantity=Decimal("2"), unit="kg"),
        BasketItemRequest(product_id="wheat_flour", quantity=Decimal("10"), unit="kg"),
        BasketItemRequest(product_id="cooking_oil", quantity=Decimal("3"), unit="L"),
        BasketItemRequest(product_id="eggs", quantity=Decimal("12"), unit="unit"),
    ]

    # Run 1: Original shopping costs (Store A=100, Store B=150, Kiryana=0)
    req_orig = BasketComparisonRequest(
        city_id="lahore",
        items=items,
        maximum_stores=3,
        shopping_method="IN_STORE",
        convenience_tolerance_minor=10_000,  # PKR 100
        store_cost_assumptions=[
            StoreCostAssumption(store_key="store_a", travel_cost_minor=10_000),
            StoreCostAssumption(store_key="store_b", travel_cost_minor=15_000),
            StoreCostAssumption(store_key="kiryana", travel_cost_minor=0),
        ],
    )
    res1 = compare_baskets(req_orig, candidate_offers=fixture_offers, reference_date=TODAY)

    singles = {s.stores[0].store_key: s.estimated_total_minor for s in res1.single_store_alternatives}
    assert singles["store_a"] == 377_000  # PKR 3,770
    assert singles["store_b"] == 382_000  # PKR 3,820
    assert singles["kiryana"] == 354_000  # PKR 3,540
    assert res1.single_store.estimated_total_minor == 354_000
    assert res1.multi_store.estimated_total_minor == 354_000
    assert res1.multi_store.solver_status == "OPTIMAL"

    # Run 2: Explicit zero additional costs -> Multi-store = PKR 3,500 (savings PKR 40), Balanced = Kiryana PKR 3,540
    req_zero = req_orig.model_copy(
        update={
            "store_cost_assumptions": [
                StoreCostAssumption(store_key="store_a", travel_cost_minor=0),
                StoreCostAssumption(store_key="store_b", travel_cost_minor=0),
                StoreCostAssumption(store_key="kiryana", travel_cost_minor=0),
            ]
        }
    )
    res2 = compare_baskets(req_zero, candidate_offers=fixture_offers, reference_date=TODAY)
    assert res2.single_store.estimated_total_minor == 354_000
    assert res2.multi_store.estimated_total_minor == 350_000
    assert res2.multi_store.store_count == 2
    assert res2.multi_store.savings_vs_baseline is not None
    assert res2.multi_store.savings_vs_baseline.estimated_savings_minor == 4_000  # PKR 40
    # Balanced within PKR 100 tolerance chooses 1-store Kiryana at PKR 3,540
    assert res2.balanced.store_count == 1
    assert res2.balanced.estimated_total_minor == 354_000
    assert res2.balanced.stores[0].store_key == "kiryana"

    # Independent exhaustive enumeration over all 3^4 = 81 assignments confirms PKR 3,500 is globally optimal
    item_costs = {
        "store_a": [35_000, 130_000, 171_000, 31_000],
        "store_b": [33_000, 140_000, 162_000, 32_000],
        "kiryana": [34_000, 125_000, 165_000, 30_000],
    }
    stores_list = ["store_a", "store_b", "kiryana"]
    exhaustive_min = min(
        sum(item_costs[s][i] for i, s in enumerate(assign))
        for assign in itertools.product(stores_list, repeat=4)
    )
    assert res2.multi_store.estimated_total_minor == exhaustive_min == 350_000

    # Test agent tools: generate_shopping_list & get_comparison_explanation
    slist = generate_shopping_list(res2, strategy="multi_store")
    assert slist.estimated_total_minor == 350_000
    assert len(slist.store_groups) == 2
    assert "Store B" in slist.copyable_text and "Private Kiryana" in slist.copyable_text

    expl = get_comparison_explanation(res2)
    assert expl["recommended_strategy"] == "balanced"
    assert len(expl["highlights"]) >= 3


# 3. EDGE CASES C-H, OFFER ELIGIBILITY, MISSING PRODUCTS, UNKNOWN COSTS & SAVINGS
def test_edge_cases_eligibility_missing_unknown_costs_and_savings():
    # Case C: 5-product basket where 1 product is unavailable -> 80% coverage, incomplete
    offers_4 = [
        _offer("p1", "s1", "Store 1", "white_sugar", 170, "1", "kg", "1", "kg"),
        _offer("p2", "s1", "Store 1", "wheat_flour", 1300, "10", "kg", "10", "kg"),
        _offer("p3", "s1", "Store 1", "cooking_oil", 550, "1", "L", "1", "L"),
        _offer("p4", "s1", "Store 1", "eggs", 300, "1", "dozen", "12", "unit"),
    ]
    req_5 = BasketComparisonRequest(
        city_id="lahore",
        items=[
            BasketItemRequest(product_id="white_sugar", quantity=Decimal("1"), unit="kg"),
            BasketItemRequest(product_id="wheat_flour", quantity=Decimal("10"), unit="kg"),
            BasketItemRequest(product_id="cooking_oil", quantity=Decimal("1"), unit="L"),
            BasketItemRequest(product_id="eggs", quantity=Decimal("12"), unit="unit"),
            BasketItemRequest(product_id="basmati_rice", quantity=Decimal("2"), unit="kg"),
        ],
        default_travel_cost_minor=0,
    )
    res_c = compare_baskets(req_5, candidate_offers=offers_4, reference_date=TODAY)
    assert res_c.single_store.coverage.fulfilled_line_count == 4
    assert res_c.single_store.coverage.missing_line_count == 1
    assert res_c.single_store.coverage.line_coverage_percentage == Decimal("80.00")
    assert res_c.single_store.coverage.is_complete_basket is False
    assert res_c.single_store.cost_completeness == "INCOMPLETE_BASKET"
    assert res_c.multi_store.savings_vs_baseline is None

    # Case D: Product subtotal PKR 3000 with unknown delivery fee -> KNOWN_SUBTOTAL_ONLY, total=None
    off_3k = _offer("p3k", "s_del", "Delivery Mart", "wheat_flour", 3000, "20", "kg", "20", "kg", store_delivery_fee_minor=None)
    req_d = BasketComparisonRequest(
        city_id="lahore",
        items=[BasketItemRequest(product_id="wheat_flour", quantity=Decimal("20"), unit="kg")],
        shopping_method="DELIVERY",
    )
    res_d = compare_baskets(req_d, candidate_offers=[off_3k], reference_date=TODAY)
    assert res_d.single_store.product_subtotal_minor == 300_000
    assert res_d.single_store.estimated_total_minor is None
    assert res_d.single_store.cost_completeness == "KNOWN_SUBTOTAL_ONLY"
    assert "delivery_fee" in res_d.single_store.unknown_cost_fields

    # Cases E, F, G, H: Offer eligibility exclusions
    item_sug = BasketItemRequest(product_id="white_sugar", quantity=Decimal("1"), unit="kg", preferred_brand="Brand A", allow_substitution=False)
    expired_off = _offer("e1", "s1", "S1", "white_sugar", 100, "1", "kg", "1", "kg", brand="Brand A", validity_end=TODAY - timedelta(days=1))
    wrong_city = _offer("e2", "s1", "S1", "white_sugar", 100, "1", "kg", "1", "kg", city_id="karachi", brand="Brand A")
    pbs_off = _offer("e3", "pbs", "PBS", "white_sugar", 140, "1", "kg", "1", "kg", price_kind="PBS_AVERAGE", brand="Brand A")
    wrong_brand = _offer("e4", "s1", "S1", "white_sugar", 150, "1", "kg", "1", "kg", brand="Brand B")
    unconf_q = _offer("e5", "k1", "K1", "white_sugar", 145, "1", "kg", "1", "kg", price_kind="USER_REPORTED_QUOTATION", brand="Brand A", is_private=True, quotation_confirmed=False)
    member_off = _offer("e6", "s1", "S1", "white_sugar", 140, "1", "kg", "1", "kg", brand="Brand A", is_membership_only=True)
    stale_off = _offer("e7", "s1", "S1", "white_sugar", 140, "1", "kg", "1", "kg", brand="Brand A", obs_date=TODAY - timedelta(days=30))

    assert "EXPIRED_OFFER" in evaluate_offer_eligibility(expired_off, item_sug, city_id="lahore", reference_date=TODAY).reason_codes
    assert "WRONG_CITY" in evaluate_offer_eligibility(wrong_city, item_sug, city_id="lahore", reference_date=TODAY).reason_codes
    assert "BENCHMARK_NOT_PURCHASABLE" in evaluate_offer_eligibility(pbs_off, item_sug, city_id="lahore", reference_date=TODAY).reason_codes
    assert "BRAND_NOT_ALLOWED" in evaluate_offer_eligibility(wrong_brand, item_sug, city_id="lahore", reference_date=TODAY).reason_codes
    assert "UNCONFIRMED_QUOTATION" in evaluate_offer_eligibility(unconf_q, item_sug, city_id="lahore", reference_date=TODAY).reason_codes
    assert "MEMBERSHIP_REQUIRED" in evaluate_offer_eligibility(member_off, item_sug, city_id="lahore", reference_date=TODAY).reason_codes
    assert "STALE_PRICE" in evaluate_offer_eligibility(stale_off, item_sug, city_id="lahore", reference_date=TODAY).reason_codes

    # Savings Audit: Baseline 3900 vs Alternative 3600 -> PKR 300 (7.69%)
    cov_ok = CoverageMetrics(requested_line_count=2, fulfilled_line_count=2, missing_line_count=0, line_coverage_percentage=Decimal("100.00"), is_complete_basket=True)
    base_s = StrategyResult(strategy="single_store", solver_status="OPTIMAL", cost_completeness="COMPLETE_ESTIMATED_COST", coverage=cov_ok, store_count=1, estimated_total_minor=390_000, explanation="base")
    alt_s = StrategyResult(strategy="multi_store", solver_status="OPTIMAL", cost_completeness="COMPLETE_ESTIMATED_COST", coverage=cov_ok, store_count=2, estimated_total_minor=360_000, explanation="alt")
    sav = SavingsCalculator().calculate(baseline=base_s, alternative=alt_s)
    assert sav is not None
    assert sav.estimated_savings_minor == 30_000
    assert sav.savings_percentage == Decimal("7.69")


# 4. API ENDPOINTS, SNAPSHOT IMMUTABILITY, REFRESH, SECURITY & SESSION ISOLATION
def test_compare_api_snapshot_immutability_security_and_limits(tmp_path):
    db_file = tmp_path / "phase6_api.db"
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

    # Session A creates & confirms a private Kiryana quotation
    q_res = client_a.post(
        "/api/v1/quotations",
        json={
            "shop_label": "Session A Kiryana",
            "city_id": "lahore",
            "quotation_date": TODAY.isoformat(),
            "items": [
                {"original_product_name": "White Sugar", "canonical_product_id": "white_sugar", "quantity": 1, "unit": "kg", "quoted_price_minor": 17000, "price_basis": "TOTAL_FOR_QUANTITY"},
            ],
        },
        headers=headers_a,
    )
    assert q_res.status_code == 201
    qid = q_res.json()["id"]
    assert client_a.post(f"/api/v1/quotations/{qid}/confirm", headers=headers_a).status_code == 200

    # Session A runs /compare/products & /compare/baskets
    prod_cmp = client_a.post(
        "/api/v1/compare/products",
        json={"city_id": "lahore", "product_id": "white_sugar", "quantity": 2, "unit": "kg"},
        headers=headers_a,
    )
    assert prod_cmp.status_code == 200
    assert len(prod_cmp.json()["offers"]) == 1

    b_res = client_a.post(
        "/api/v1/compare/baskets",
        json={
            "city_id": "lahore",
            "items": [{"product_id": "white_sugar", "quantity": 2, "unit": "kg"}],
            "maximum_stores": 2,
            "shopping_method": "IN_STORE",
            "default_travel_cost_minor": 0,
        },
        headers=headers_a,
    )
    assert b_res.status_code == 201
    cid = b_res.json()["comparison_id"]
    assert b_res.json()["single_store"]["estimated_total_minor"] == 34_000

    # History & Refresh create a NEW snapshot without altering original
    assert len(client_a.get("/api/v1/compare/history").json()) == 1
    ref_res = client_a.post(f"/api/v1/compare/{cid}/refresh", headers=headers_a)
    assert ref_res.status_code == 201
    assert ref_res.json()["comparison_id"] != cid
    assert client_a.get(f"/api/v1/compare/{cid}").json()["comparison_id"] == cid
    assert len(client_a.get("/api/v1/compare/history").json()) == 2

    # Shopping list generation
    sl_res = client_a.post(
        f"/api/v1/compare/{cid}/shopping-list",
        json={"strategy": "balanced"},
        headers=headers_a,
    )
    assert sl_res.status_code == 200
    assert sl_res.json()["estimated_total_minor"] == 34_000

    # Session B cannot access Session A's saved comparison OR Session A's private quotation in its own comparison!
    client_b = TestClient(app)
    r_hh_b = client_b.get("/api/v1/household")
    headers_b = {"X-CSRF-Token": r_hh_b.cookies["rashan360_csrf"]}
    assert client_b.get(f"/api/v1/compare/{cid}").status_code == 404
    assert client_b.get("/api/v1/compare/history").json() == []

    b_res_b = client_b.post(
        "/api/v1/compare/baskets",
        json={
            "city_id": "lahore",
            "items": [{"product_id": "white_sugar", "quantity": 2, "unit": "kg"}],
            "default_travel_cost_minor": 0,
        },
        headers=headers_b,
    )
    assert b_res_b.status_code == 201
    assert b_res_b.json()["single_store"]["coverage"]["fulfilled_line_count"] == 0

    # Oversized basket (> 40 items) and invalid product rejected (422)
    oversized = client_a.post(
        "/api/v1/compare/baskets",
        json={
            "city_id": "lahore",
            "items": [{"product_id": "white_sugar", "quantity": 1, "unit": "kg"}] * 41,
        },
        headers=headers_a,
    )
    assert oversized.status_code == 422

    bad_prod = client_a.post(
        "/api/v1/compare/baskets",
        json={
            "city_id": "lahore",
            "items": [{"product_id": "nonexistent_item", "quantity": 1, "unit": "kg"}],
        },
        headers=headers_a,
    )
    assert bad_prod.status_code == 422

    # CSRF protection enforced
    no_csrf = client_a.post(
        "/api/v1/compare/baskets",
        json={"city_id": "lahore", "items": [{"product_id": "white_sugar", "quantity": 1, "unit": "kg"}]},
    )
    assert no_csrf.status_code == 403
    engine.dispose()
