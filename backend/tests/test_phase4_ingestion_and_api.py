"""Phase 4 automated tests: safe downloader/SSRF, PBS Excel parser, notified applicability, price changes, and APIs."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.ingestion.downloader import (
    DownloadSecurityError,
    SafeSourceDownloader,
    validate_approved_url,
)
from app.ingestion.notified.applicability import NotifiedPriceApplicabilityService
from app.ingestion.notified.importer import import_notified_csv
from app.ingestion.pbs.excel_parser import PBSExcelParser, PBSParseError
from app.ingestion.pbs.pipeline import import_pbs_excel_file
from app.main import create_app
from app.models.base import utcnow
from app.models.household import BudgetCycle, Household, HouseholdSession
from app.models.planning import HouseholdEvent, ShoppingPlan
from app.models.pricing import DataSource, IngestionRun, NotifiedPriceRule, SourceDocument
from app.services.freshness_service import evaluate_freshness
from app.services.price_change_service import compute_price_changes
from app.services.seed import seed_reference_data

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SAMPLE_PBS_26 = REPO_ROOT / "data" / "raw" / "pbs" / "Annex_26.11.2026.xlsx"
SAMPLE_PBS_19 = REPO_ROOT / "data" / "raw" / "pbs" / "Annex_19.11.2026.xlsx"


def test_safe_downloader_ssrf_and_validation(tmp_path: Path) -> None:
    # Reject disallowed URLs, localhost, private IPs, HTTP, executables
    for bad_url in (
        "http://www.pbs.gov.pk/file.xlsx",
        "https://localhost/file.xlsx",
        "https://127.0.0.1/file.xlsx",
        "https://192.168.1.10/file.xlsx",
        "https://evil.example/Annex.xlsx",
        "https://www.pbs.gov.pk/payload.exe",
    ):
        with pytest.raises(DownloadSecurityError):
            validate_approved_url(bad_url)

    # Mock valid download, unsafe redirect, oversized file, unexpected content-type, timeout
    def handler(request: httpx.Request) -> httpx.Response:
        if "valid.xlsx" in str(request.url):
            return httpx.Response(
                200,
                headers={"content-type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
                content=b"PK\x03\x04valid-xlsx-bytes",
            )
        if "bad-redirect.xlsx" in str(request.url):
            return httpx.Response(302, headers={"location": "https://127.0.0.1/secret"})
        if "huge.xlsx" in str(request.url):
            return httpx.Response(
                200,
                headers={"content-type": "application/octet-stream"},
                content=b"x" * 2048,
            )
        if "html.xlsx" in str(request.url):
            return httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html>nope</html>")
        if "timeout.xlsx" in str(request.url):
            raise httpx.ReadTimeout("timed out")
        return httpx.Response(500)

    dl = SafeSourceDownloader(
        tmp_path,
        max_retries=0,
        max_bytes=1024,
        transport=httpx.MockTransport(handler),
    )

    doc = dl.download("https://www.pbs.gov.pk/wp-content/uploads/valid.xlsx")
    assert doc.file_path.exists()
    assert len(doc.sha256) == 64

    with pytest.raises(DownloadSecurityError):
        dl.download("https://www.pbs.gov.pk/bad-redirect.xlsx")
    with pytest.raises(DownloadSecurityError):
        dl.download("https://www.pbs.gov.pk/huge.xlsx")
    with pytest.raises(DownloadSecurityError):
        dl.download("https://www.pbs.gov.pk/html.xlsx")
    with pytest.raises(RuntimeError):
        dl.download("https://www.pbs.gov.pk/timeout.xlsx")
    with pytest.raises(RuntimeError):
        dl.download("https://www.pbs.gov.pk/server-error.xlsx")


def test_pbs_parser_rejects_unknown_schema_and_inconsistent_range(tmp_path: Path) -> None:
    parser = PBSExcelParser()

    # Unknown schema (missing Appendix-A)
    bad_wb = openpyxl.Workbook()
    bad_wb.active.title = "WrongSheet"
    bad_path = tmp_path / "wrong.xlsx"
    bad_wb.save(bad_path)
    with pytest.raises(PBSParseError):
        parser.parse_file(bad_path)

    # Inconsistent MIN > AVG row is rejected without crashing valid rows
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Appendix-A"
    ws.append(["SL.", None, None, "Lahore (05)", None, None])
    ws.append(["NO.", "DESCRIPTION", "UNIT", "MIN", "AVG", "MAX"])
    ws.append([None, None, None, "PRICES ON 26-11-2026"])
    ws.append([1, "Sugar Refined", "1 Kg", 150, 140, 160])  # Invalid: min > avg
    ws.append([2, "Potatoes", "1 Kg", 90, 100, 110])  # Valid
    test_xlsx = tmp_path / "range_check.xlsx"
    wb.save(test_xlsx)

    parsed = parser.parse_file(test_xlsx)
    assert len(parsed.rows) == 1
    assert parsed.rows[0].original_description == "Potatoes"
    assert len(parsed.rejected) == 1
    assert "inconsistent_range" in str(parsed.rejected[0]["reason"])


def test_notified_price_applicability_and_csv_importer(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'notified.db').as_posix()}")
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)
    svc = NotifiedPriceApplicabilityService()

    try:
        with sf() as db:
            seed_reference_data(db)
            doc = SourceDocument(
                data_source_id="punjab_doi",
                document_title="DC Lahore Notification #101",
                verification_status="verified_official",
            )
            db.add(doc)
            db.flush()

            # Active verified rule for Lahore white_sugar grade=standard
            r_valid = NotifiedPriceRule(
                source_document_id=doc.id,
                canonical_product_id="white_sugar",
                jurisdiction_type="district",
                province="Punjab",
                district="Lahore",
                applicable_product_grade="standard",
                maximum_price_minor=14500,
                package_quantity=Decimal("1"),
                package_unit="kg",
                effective_start=date(2026, 11, 1),
                effective_end=date(2026, 11, 30),
                verification_status="verified_official",
            )
            # Expired rule
            r_expired = NotifiedPriceRule(
                source_document_id=doc.id,
                canonical_product_id="potatoes",
                jurisdiction_type="district",
                province="Punjab",
                district="Lahore",
                maximum_price_minor=10000,
                package_quantity=Decimal("1"),
                package_unit="kg",
                effective_start=date(2026, 10, 1),
                effective_end=date(2026, 10, 31),
                verification_status="verified_official",
            )
            # Unverified rule
            r_unverified = NotifiedPriceRule(
                source_document_id=doc.id,
                canonical_product_id="onions",
                jurisdiction_type="district",
                province="Punjab",
                district="Lahore",
                maximum_price_minor=12000,
                package_quantity=Decimal("1"),
                package_unit="kg",
                effective_start=date(2026, 11, 1),
                verification_status="unverified",
            )
            db.add_all([r_valid, r_expired, r_unverified])
            db.commit()

            # 1. Exact match
            res1 = svc.lookup(
                db,
                canonical_product_id="white_sugar",
                district="Lahore",
                transaction_date=date(2026, 11, 15),
                grade="standard",
            )
            assert res1.outcome == "APPLICABLE_VERIFIED_RULE"
            assert res1.maximum_price_minor == 14500

            # 2. Wrong district
            res2 = svc.lookup(
                db,
                canonical_product_id="white_sugar",
                district="Multan",
                transaction_date=date(2026, 11, 15),
                grade="standard",
            )
            assert res2.outcome == "NO_APPLICABLE_RULE"

            # 3. Expired rule
            res3 = svc.lookup(
                db,
                canonical_product_id="potatoes",
                district="Lahore",
                transaction_date=date(2026, 11, 15),
            )
            assert res3.outcome == "NO_APPLICABLE_RULE"

            # 4. Unverified rule
            res4 = svc.lookup(
                db,
                canonical_product_id="onions",
                district="Lahore",
                transaction_date=date(2026, 11, 15),
            )
            assert res4.outcome == "UNVERIFIED_RULE"

            # 5. Wrong grade
            res5 = svc.lookup(
                db,
                canonical_product_id="white_sugar",
                district="Lahore",
                transaction_date=date(2026, 11, 15),
                grade="organic",
            )
            assert res5.outcome == "NO_APPLICABLE_RULE"

            # 6. Insufficient info
            res6 = svc.lookup(
                db,
                canonical_product_id="white_sugar",
                district="",
                transaction_date=None,
            )
            assert res6.outcome == "INSUFFICIENT_INFORMATION"

            # 7. Conflicting verified rules
            db.add(
                NotifiedPriceRule(
                    source_document_id=doc.id,
                    canonical_product_id="white_sugar",
                    jurisdiction_type="district",
                    province="Punjab",
                    district="Lahore",
                    applicable_product_grade="standard",
                    maximum_price_minor=15500,
                    package_quantity=Decimal("1"),
                    package_unit="kg",
                    effective_start=date(2026, 11, 10),
                    effective_end=date(2026, 11, 30),
                    verification_status="verified_official",
                )
            )
            db.commit()
            res7 = svc.lookup(
                db,
                canonical_product_id="white_sugar",
                district="Lahore",
                transaction_date=date(2026, 11, 15),
                grade="standard",
            )
            assert res7.outcome == "CONFLICTING_RULES"

            # 8. Manual CSV dry-run and real import
            csv_file = tmp_path / "manual_notified.csv"
            csv_file.write_text(
                "authority,notification_reference,source_url,publication_date,district,"
                "commodity_name,specification,grade,package_quantity,package_unit,"
                "maximum_price_pkr,effective_start,effective_end,verification_status\n"
                "DC Multan,REF-1,https://doi.punjab.gov.pk/prices,2026-11-20,Multan,"
                "White Sugar,Refined,standard,1,kg,148.00,2026-11-20,2026-11-30,verified_official\n",
                encoding="utf-8",
            )
            dry = import_notified_csv(db, csv_file, dry_run=True)
            assert dry.rows_inserted == 1
            real = import_notified_csv(db, csv_file, dry_run=False)
            assert real.rows_inserted == 1
    finally:
        engine.dispose()


@pytest.mark.skipif(
    not (SAMPLE_PBS_26.exists() and SAMPLE_PBS_19.exists()),
    reason="Authentic PBS Annex xlsx files not present locally",
)
def test_authentic_pbs_import_history_changes_events_and_api(tmp_path: Path) -> None:
    db_file = tmp_path / "pbs_api.db"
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
        # Create an approved shopping plan so PRICE_SNAPSHOT_IMPORTED event emission is verified
        sess = HouseholdSession(
            token_hash="pbs-event-hash",
            expires_at=utcnow() + timedelta(days=7),
        )
        db.add(sess)
        db.flush()
        hh = Household(session_id=sess.id, city_id="lahore", household_size=5)
        db.add(hh)
        db.flush()
        cycle = BudgetCycle(
            household_id=hh.id,
            cycle_start_date=date(2026, 11, 1),
            reset_date=date(2026, 12, 1),
            allocated_budget_minor=2500000,
        )
        db.add(cycle)
        db.flush()
        db.add(
            ShoppingPlan(
                household_id=hh.id,
                budget_cycle_id=cycle.id,
                plan_status="approved",
            )
        )
        db.commit()

        # Import 2 authentic weeks
        r1 = import_pbs_excel_file(
            db,
            SAMPLE_PBS_19,
            document_url="https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_19.11.2026.xlsx",
        )
        assert r1.records_inserted > 900
        assert r1.events_emitted == 1

        r2 = import_pbs_excel_file(
            db,
            SAMPLE_PBS_26,
            document_url="https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_26.11.2026.xlsx",
        )
        assert r2.records_inserted > 900
        assert r2.events_emitted == 1

        # Duplicate re-import inserts 0 rows and emits 0 new events
        r2_dup = import_pbs_excel_file(
            db,
            SAMPLE_PBS_26,
            document_url="https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_26.11.2026.xlsx",
        )
        assert r2_dup.duplicate_document is True
        assert r2_dup.records_inserted == 0
        assert r2_dup.events_emitted == 0

        # Price change detection for Lahore Wheat Flour (2551.02 -> 2830.03)
        changes = compute_price_changes(
            db, city_id="lahore", canonical_product_id="wheat_flour", price_kind="PBS_AVERAGE"
        )
        assert len(changes) == 1
        assert changes[0].is_first_observation is False
        assert changes[0].previous_price_minor == 255102
        assert changes[0].new_price_minor == 283003
        assert changes[0].absolute_change_minor == 27901

    # Verify all Phase 4 REST endpoints
    with TestClient(app) as client:
        ds_status = client.get("/api/v1/data-status").json()
        assert ds_status["verified_pbs_cities_count"] == 17
        assert ds_status["official_price_observations_count"] >= 1900
        assert ds_status["latest_observation_date"] == "2026-11-26"
        assert ds_status["notified_feeds_status"] == "blocked_no_verified_public_source"

        latest_lhr = client.get("/api/v1/prices/latest?city_id=lahore").json()
        assert len(latest_lhr) >= 15

        # Unsupported city returns empty list (never silently substitutes Lahore)
        assert client.get("/api/v1/prices/latest?city_id=unknown_town").json() == []

        hist = client.get(
            "/api/v1/prices/history?city_id=lahore&product_id=wheat_flour&price_kind=PBS_AVERAGE"
        ).json()
        assert len(hist) == 2
        assert hist[0]["observation_date"] == "2026-11-19"
        assert hist[1]["observation_date"] == "2026-11-26"

        ch = client.get("/api/v1/prices/changes?city_id=lahore&product_id=wheat_flour").json()
        assert len(ch) == 1
        assert ch[0]["new_price_pkr"] == "2830.03"

        assert client.get("/api/v1/prices/notified").json() == []
        assert client.get("/api/v1/data-sources/pbs_spi").status_code == 200
        docs = client.get("/api/v1/data-sources/pbs_spi/documents").json()
        assert len(docs) == 2


def test_freshness_states_and_failed_ingestion_recording(tmp_path: Path) -> None:
    ref = date(2026, 11, 30)
    assert evaluate_freshness(date(2026, 11, 26), freshness_policy="weekly", reference_date=ref) == "current_for_source"
    assert evaluate_freshness(date(2026, 11, 15), freshness_policy="weekly", reference_date=ref) == "aging"
    assert evaluate_freshness(date(2026, 10, 1), freshness_policy="weekly", reference_date=ref) == "stale"
    assert evaluate_freshness(None, freshness_policy="weekly", reference_date=ref) == "unavailable"
    assert evaluate_freshness(date(2026, 11, 26), verification_status="unverified", reference_date=ref) == "verification_required"

    # Failed import records IngestionRun(status="failed") without disturbing DB
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'fail_run.db').as_posix()}")
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)
    bad_wb = openpyxl.Workbook()
    bad_wb.active.title = "InvalidSheet"
    bad_path = tmp_path / "bad.xlsx"
    bad_wb.save(bad_path)
    try:
        with sf() as db:
            seed_reference_data(db)
            with pytest.raises(PBSParseError):
                import_pbs_excel_file(db, bad_path)
            failed_runs = db.query(IngestionRun).filter(IngestionRun.status == "failed").all()
            assert len(failed_runs) == 1
            assert "PBSParseError" in (failed_runs[0].error_summary or "")
    finally:
        engine.dispose()
