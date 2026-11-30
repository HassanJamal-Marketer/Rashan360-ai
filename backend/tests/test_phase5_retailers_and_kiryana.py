"""Phase 5 comprehensive automated tests: retailer connectors, offers, normalization, Kiryana Connect, security, and events."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.ingestion.downloader import DownloadSecurityError
from app.ingestion.retailers.base import (
    RawRetailRecord,
    evaluate_promotional_offer,
)
from app.ingestion.retailers.catalogue_importer import (
    RetailCatalogueImporter,
    load_manual_csv_records,
)
from app.ingestion.retailers.connectors.avenzo import (
    AvenzoConnector,
    parse_avenzo_product_html,
    validate_retailer_url,
)
from app.ingestion.retailers.registry import seed_verified_retailer_directory
from app.main import create_app
from app.models.planning import HouseholdEvent
from app.models.pricing import IngestionRun, PriceObservation
from app.services.quotation_parser import compute_quotation_item_math
from app.services.seed import seed_reference_data


@pytest.fixture()
def phase5_env(tmp_path):
    db_file = tmp_path / "phase5_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(engine)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as db:
        seed_reference_data(db)
        seed_verified_retailer_directory(db)

    settings = Settings(database_url=db_url, app_env="test")
    app = create_app(settings)
    client = TestClient(app)
    yield app, client, SessionFactory
    engine.dispose()


def _create_session_headers(client: TestClient) -> dict[str, str]:
    resp = client.get("/api/v1/household")
    assert resp.status_code == 200
    csrf = resp.cookies.get("rashan360_csrf")
    assert csrf
    return {"X-CSRF-Token": csrf}


# 1. SOURCE & SSRF SECURITY TESTS
def test_retailer_url_security_and_transport_guards():
    assert validate_retailer_url("https://www.getavenzo.com/products/sugar-1kg")

    for bad_url in [
        "http://www.getavenzo.com/products/sugar-1kg",
        "https://evil.example.com/products/sugar-1kg",
        "https://127.0.0.1/products/sugar-1kg",
        "https://localhost/products/sugar-1kg",
        "https://www.getavenzo.com/api/private",
        "https://www.getavenzo.com/checkout",
    ]:
        with pytest.raises(DownloadSecurityError):
            validate_retailer_url(bad_url)

    # Unsafe redirect rejected
    def redirect_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://evil.example.com/p"})

    conn_redir = AvenzoConnector(transport=httpx.MockTransport(redirect_handler), rate_limit_delay_seconds=0)
    with pytest.raises(DownloadSecurityError):
        conn_redir.discover_catalogue()

    # Invalid content-type rejected
    def bad_ct_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/javascript"}, content=b"alert(1)")

    conn_ct = AvenzoConnector(transport=httpx.MockTransport(bad_ct_handler), rate_limit_delay_seconds=0)
    with pytest.raises(DownloadSecurityError):
        conn_ct.discover_catalogue()

    # Oversized response rejected
    def huge_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/xml"}, content=b"x" * 2048)

    conn_huge = AvenzoConnector(
        transport=httpx.MockTransport(huge_handler),
        max_response_bytes=512,
        rate_limit_delay_seconds=0,
    )
    with pytest.raises(DownloadSecurityError):
        conn_huge.discover_catalogue()


# 2. OFFER EVALUATION TESTS
def test_promotional_offer_evaluation_deterministic():
    today = date(2026, 11, 30)

    # Active promo with regular price
    active = evaluate_promotional_offer(
        advertised_minor=18000,
        regular_minor=20000,
        promo_minor=18000,
        offer_start=today - timedelta(days=2),
        offer_end=today + timedelta(days=3),
        reference_date=today,
    )
    assert active.is_promotional and active.is_currently_active and not active.is_expired
    assert active.discount_amount_minor == 2000
    assert active.discount_percentage == Decimal("10.00")

    # Expired promo
    expired = evaluate_promotional_offer(
        advertised_minor=18000,
        regular_minor=20000,
        promo_minor=18000,
        offer_start=today - timedelta(days=10),
        offer_end=today - timedelta(days=1),
        reference_date=today,
    )
    assert expired.is_expired and not expired.is_currently_active

    # Future promo
    future = evaluate_promotional_offer(
        advertised_minor=18000,
        regular_minor=20000,
        promo_minor=18000,
        offer_start=today + timedelta(days=2),
        offer_end=today + timedelta(days=10),
        reference_date=today,
    )
    assert future.is_future and not future.is_currently_active

    # Membership-only + missing regular price -> never fabricates discount %
    member_only = evaluate_promotional_offer(
        advertised_minor=17500,
        regular_minor=None,
        promo_minor=17500,
        offer_start=None,
        offer_end=None,
        minimum_quantity=Decimal("2"),
        is_membership_only=True,
        reference_date=today,
    )
    assert member_only.is_conditional
    assert member_only.discount_percentage is None
    assert "Regular price not published" in member_only.eligibility_note


# 3. CATALOGUE NORMALIZATION, BRAND PRESERVATION, LOCATION SCOPE & EVENTS TESTS
def test_catalogue_import_variants_location_scope_and_change_events(phase5_env):
    app, client, SessionFactory = phase5_env

    # Create a Lahore household so RETAIL_PRICE_SNAPSHOT_IMPORTED event is recorded
    headers = _create_session_headers(client)
    resp_hh = client.put("/api/v1/household", json={"city_id": "lahore"}, headers=headers)
    assert resp_hh.status_code == 200

    importer = RetailCatalogueImporter()
    day1 = date(2026, 11, 25)
    day2 = date(2026, 11, 30)

    records_day1 = [
        # 4 distinct brand/package variants of Sugar (must NOT collapse into one variant)
        RawRetailRecord("Avenzo", "SKU-SUG-A1", "Brand A Sugar 1KG", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("180"), day1, brand="Brand A", availability="available"),
        RawRetailRecord("Avenzo", "SKU-SUG-A500", "Brand A Sugar 500GM", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("95"), day1, brand="Brand A", availability="available"),
        RawRetailRecord("Avenzo", "SKU-SUG-B1", "Brand B White Sugar 1KG", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("185"), day1, brand="Brand B", availability="unknown"),
        RawRetailRecord("Avenzo", "SKU-SUG-U1", "Unbranded Sugar 1KG", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("170"), day1, brand=None, availability="available"),
        # Cooking oil vs Ghee separation
        RawRetailRecord("Avenzo", "SKU-OIL-3L", "Dalda Cooking Oil 3 L", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("1650"), day1, brand="Dalda", availability="available"),
        RawRetailRecord("Avenzo", "SKU-GHEE-1K", "Mezan Banaspti Ghee 1 kg", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("522"), day1, brand="Mezan", availability="available"),
        # Eggs dozen math
        RawRetailRecord("Avenzo", "SKU-EGG-12", "Farm Eggs 12 units", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("300"), day1, availability="available"),
        # Invalid records that must be rejected
        RawRetailRecord("Avenzo", "SKU-BAD-PRICE", "Sugar 1kg", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("-50"), day1),
        RawRetailRecord("Avenzo", "SKU-BAD-SCOPE", "Sugar 1kg", "Lahore", "INVALID_SCOPE", Decimal("180"), day1),
        RawRetailRecord("Avenzo", "SKU-NO-UNIT", "Mystery Sugar Pack", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("180"), day1),
        # Powdered milk must NOT merge into fresh_milk or packaged_milk
        RawRetailRecord("Avenzo", "SKU-POWDER", "Nido Powdered Milk 800g", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("1900"), day1, brand="Nido"),
    ]

    with SessionFactory() as db:
        # Dry run first -> DB must stay empty
        dry = importer.import_records(
            db,
            records_day1,
            data_source_id="retailer_avenzo",
            retailer_name="Avenzo",
            document_title="Test Day 1 Dry",
            document_url="https://www.getavenzo.com/sitemap.xml",
            raw_content_bytes=b"day1-v1",
            dry_run=True,
        )
        assert dry.dry_run is True
        assert dry.records_inserted == 7
        assert dry.records_rejected == 3
        assert dry.unmapped_review_count == 1
        assert db.query(PriceObservation).count() == 0

        # Real import Day 1
        res1 = importer.import_records(
            db,
            records_day1,
            data_source_id="retailer_avenzo",
            retailer_name="Avenzo",
            document_title="Test Day 1",
            document_url="https://www.getavenzo.com/sitemap.xml",
            raw_content_bytes=b"day1-v1",
        )
        assert res1.records_inserted == 7
        assert res1.records_rejected == 3

        # Duplicate import Day 1 -> 0 new inserts, 7 skipped duplicates, 0 duplicate events
        res_dup = importer.import_records(
            db,
            records_day1,
            data_source_id="retailer_avenzo",
            retailer_name="Avenzo",
            document_title="Test Day 1",
            document_url="https://www.getavenzo.com/sitemap.xml",
            raw_content_bytes=b"day1-v1",
        )
        assert res_dup.records_inserted == 0
        assert res_dup.records_skipped_duplicate == 7

        # Day 2 genuine price change on SKU-SUG-A1 (180 -> 190) and unchanged SKU-SUG-A500 (95 -> 95)
        records_day2 = [
            RawRetailRecord("Avenzo", "SKU-SUG-A1", "Brand A Sugar 1KG", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("190"), day2, brand="Brand A", availability="available"),
            RawRetailRecord("Avenzo", "SKU-SUG-A500", "Brand A Sugar 500GM", "Lahore", "DELIVERY_AREA_VERIFIED", Decimal("95"), day2, brand="Brand A", availability="available"),
        ]
        res2 = importer.import_records(
            db,
            records_day2,
            data_source_id="retailer_avenzo",
            retailer_name="Avenzo",
            document_title="Test Day 2",
            document_url="https://www.getavenzo.com/sitemap.xml",
            raw_content_bytes=b"day2-v1",
        )
        assert res2.records_inserted == 2
        assert res2.price_changes_detected == 1  # Only SKU-SUG-A1 changed

        events = list(
            db.scalars(
                select(HouseholdEvent).where(
                    HouseholdEvent.event_type == "RETAIL_PRICE_SNAPSHOT_IMPORTED"
                )
            )
        )
        assert len(events) == 2

    # Verify exact financial normalized unit prices via API + zero cross-city leakage to Sargodha
    r_lhr = client.get("/api/v1/retail-prices?city_id=lahore")
    assert r_lhr.status_code == 200
    by_sku = {item["retailer_product_id"]: item for item in r_lhr.json()}
    # Note: latest for SKU-SUG-A1 is 190/kg, SKU-SUG-A500 is 95 for 500g = 190/kg
    assert Decimal(by_sku["SKU-SUG-A500"]["normalized_unit_price"]) == Decimal("190.0000")
    assert Decimal(by_sku["SKU-OIL-3L"]["normalized_unit_price"]) == Decimal("550.0000")
    assert Decimal(by_sku["SKU-EGG-12"]["normalized_unit_price"]) == Decimal("25.0000")
    assert by_sku["SKU-OIL-3L"]["canonical_product_id"] == "cooking_oil"
    assert by_sku["SKU-GHEE-1K"]["canonical_product_id"] == "vegetable_ghee"

    # Sargodha must NOT inherit Lahore prices
    r_sgd = client.get("/api/v1/retail-prices?city_id=sargodha")
    assert r_sgd.status_code == 200
    assert r_sgd.json() == []

    # Price change endpoint returns the 1 genuine change (180 -> 190)
    r_chg = client.get("/api/v1/retail-prices/changes?city_id=lahore")
    assert r_chg.status_code == 200
    changes = r_chg.json()
    assert len(changes) == 1
    assert changes[0]["previous_price_pkr"] == "180.00"
    assert changes[0]["new_price_pkr"] == "190.00"


# 4. KIRYANA CONNECT WORKFLOW, PARSER, FINANCIAL MATH & SESSION ISOLATION TESTS
def test_kiryana_connect_workflow_parser_math_and_session_isolation(phase5_env):
    app, client_a, SessionFactory = phase5_env
    headers_a = _create_session_headers(client_a)

    # Financial precision checks
    _, u1, p1, _ = compute_quotation_item_math(quantity=Decimal("1"), unit="kg", quoted_price_minor=18000, price_basis="TOTAL_FOR_QUANTITY")
    assert (u1, p1) == ("kg", Decimal("180.0000"))
    _, u2, p2, _ = compute_quotation_item_math(quantity=Decimal("500"), unit="g", quoted_price_minor=9500, price_basis="TOTAL_FOR_QUANTITY")
    assert (u2, p2) == ("kg", Decimal("190.0000"))
    _, u3, p3, _ = compute_quotation_item_math(quantity=Decimal("3"), unit="L", quoted_price_minor=165000, price_basis="TOTAL_FOR_QUANTITY")
    assert (u3, p3) == ("L", Decimal("550.0000"))
    _, u4, p4, _ = compute_quotation_item_math(quantity=Decimal("12"), unit="unit", quoted_price_minor=30000, price_basis="TOTAL_FOR_QUANTITY")
    assert (u4, p4) == ("unit", Decimal("25.0000"))

    # Parse pasted quotation text including an ambiguous line
    pasted = (
        "Cheeni 2 kg - Rs 340\n"
        "Aata 10 kg - Rs 1250\n"
        "Cooking oil 3 L - Rs 1650\n"
        "Anday 1 dozen - Rs 300\n"
        "Cheeni 2kg 170\n"
    )
    r_parse = client_a.post("/api/v1/quotations/parse-text", json={"text": pasted}, headers=headers_a)
    assert r_parse.status_code == 200
    parsed = r_parse.json()
    assert len(parsed) == 5
    assert parsed[0]["price_basis"] == "TOTAL_FOR_QUANTITY"
    assert Decimal(parsed[0]["normalized_unit_price"]) == Decimal("170.0000")
    # Ambiguous line "Cheeni 2kg 170" MUST be UNKNOWN & needs_clarification
    assert parsed[4]["price_basis"] == "UNKNOWN"
    assert parsed[4]["needs_clarification"] is True
    assert parsed[4]["normalized_unit_price"] is None

    # Create quotation with ambiguous item -> review_required, confirmation blocked!
    r_amb = client_a.post(
        "/api/v1/quotations",
        json={
            "shop_label": "My Neighborhood Kiryana",
            "city_id": "lahore",
            "quotation_date": "2026-11-30",
            "source_type": "whatsapp_quotation",
            "sharing_consent_status": "private",
            "items": [
                {
                    "original_product_name": "White Sugar",
                    "canonical_product_id": "white_sugar",
                    "quantity": 2,
                    "unit": "kg",
                    "quoted_price_minor": 17000,
                    "price_basis": "UNKNOWN",
                }
            ],
        },
        headers=headers_a,
    )
    assert r_amb.status_code == 201
    amb_id = r_amb.json()["id"]
    assert r_amb.json()["review_status"] == "review_required"

    r_confirm_blocked = client_a.post(f"/api/v1/quotations/{amb_id}/confirm", headers=headers_a)
    assert r_confirm_blocked.status_code == 422

    # Edit draft to clarify exact Scenario F items (Total PKR 3540)
    r_patch = client_a.patch(
        f"/api/v1/quotations/{amb_id}",
        json={
            "items": [
                {"original_product_name": "Sugar", "canonical_product_id": "white_sugar", "quantity": 2, "unit": "kg", "quoted_price_minor": 34000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "Flour", "canonical_product_id": "wheat_flour", "quantity": 10, "unit": "kg", "quoted_price_minor": 125000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "Cooking oil", "canonical_product_id": "cooking_oil", "quantity": 3, "unit": "L", "quoted_price_minor": 165000, "price_basis": "TOTAL_FOR_QUANTITY"},
                {"original_product_name": "Eggs", "canonical_product_id": "eggs", "quantity": 12, "unit": "unit", "quoted_price_minor": 30000, "price_basis": "TOTAL_FOR_QUANTITY"},
            ]
        },
        headers=headers_a,
    )
    assert r_patch.status_code == 200
    patched = r_patch.json()
    assert patched["total_pkr"] == "3540.00"
    assert patched["review_status"] == "draft"
    norm_by_name = {it["original_product_name"]: Decimal(it["normalized_unit_price"]) for it in patched["items"]}
    assert norm_by_name["Sugar"] == Decimal("170.0000")
    assert norm_by_name["Flour"] == Decimal("125.0000")
    assert norm_by_name["Cooking oil"] == Decimal("550.0000")
    assert norm_by_name["Eggs"] == Decimal("25.0000")

    # Confirm quotation -> creates private USER_REPORTED_QUOTATION observations + QUOTATION_CONFIRMED event
    r_conf = client_a.post(f"/api/v1/quotations/{amb_id}/confirm", headers=headers_a)
    assert r_conf.status_code == 200
    assert r_conf.json()["review_status"] == "confirmed"

    # Duplicate confirmation blocked (409)
    r_dup_conf = client_a.post(f"/api/v1/quotations/{amb_id}/confirm", headers=headers_a)
    assert r_dup_conf.status_code == 409

    # Private quotation prices endpoint returns 4 observations
    r_qprices = client_a.get(f"/api/v1/quotations/{amb_id}/prices")
    assert r_qprices.status_code == 200
    assert len(r_qprices.json()) == 4

    # Public /api/v1/retail-prices MUST NOT expose private household quotations
    r_pub = client_a.get("/api/v1/retail-prices?city_id=lahore")
    assert r_pub.status_code == 200
    assert all(p["price_kind"] == "RETAILER_ADVERTISED" for p in r_pub.json())
    assert len(r_pub.json()) == 0

    # Session B MUST NOT access Session A's quotation
    client_b = TestClient(app)
    headers_b = _create_session_headers(client_b)
    assert client_b.get(f"/api/v1/quotations/{amb_id}").status_code == 404
    assert client_b.get("/api/v1/quotations").json() == []
    assert client_b.delete(f"/api/v1/quotations/{amb_id}", headers=headers_b).status_code == 404

    # Archive & Delete by Session A
    assert client_a.post(f"/api/v1/quotations/{amb_id}/archive", headers=headers_a).status_code == 200
    assert client_a.delete(f"/api/v1/quotations/{amb_id}", headers=headers_a).status_code == 204
    assert client_a.get(f"/api/v1/quotations/{amb_id}").status_code == 404


def test_manual_csv_loader_and_avenzo_jsonld_parser():
    sample_html = """
    <html><head>
    <script type="application/ld+json">
    [{"@context":"https://schema.org","@type":"Product","name":"Dalda Cooking Oil 1 kg","sku":"SKU-00105","url":"https://www.getavenzo.com/products/dalda-cooking-oil-1-kg","brand":{"@type":"Brand","name":"Dalda"},"category":"Grocery & Staples","offers":{"@type":"Offer","price":584,"priceCurrency":"PKR","availability":"https://schema.org/InStock","areaServed":{"@type":"City","name":"Lahore"}}}]
    </script></head></html>
    """
    rec = parse_avenzo_product_html(sample_html, "https://www.getavenzo.com/products/dalda-cooking-oil-1-kg", observation_date=date(2026, 11, 30))
    assert rec is not None
    assert rec.retailer_product_id == "SKU-00105"
    assert rec.advertised_price_pkr == Decimal("584")
    assert rec.location_scope == "DELIVERY_AREA_VERIFIED"
    assert rec.availability == "available"

    csv_bytes = (
        b"retailer_name,retailer_product_id,store_name,city,location_scope,product_name,brand,specification,package_quantity,package_unit,advertised_price,regular_price,currency,availability,observation_date,offer_start,offer_end,offer_conditions,source_url,source_document_reference\n"
        b"METRO Pakistan,M-1,METRO Model Town Store,Lahore,BRANCH_VERIFIED,White Sugar 1 kg,Guard,Refined,1,kg,175.00,,PKR,available,2026-11-30,,,,,https://www.metro.pk/stores,REF-1\n"
    )
    recs, errs = load_manual_csv_records(csv_bytes)
    assert len(errs) == 0
    assert len(recs) == 1
    assert recs[0].advertised_price_pkr == Decimal("175.00")
