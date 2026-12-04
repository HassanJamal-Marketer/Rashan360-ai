"""Phase 14 production readiness, single-origin SPA, rate-limiting, and persistence tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security.session import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME
from scripts.init_production_db import init_production_database


def test_health_liveness_readiness_and_production_headers_and_cookies(tmp_path: Path):
    db_file = tmp_path / "prod_check.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    init_res = init_production_database(db_url)
    assert init_res["status"] == "ok"
    assert int(init_res["cities_count"]) >= 10
    assert int(init_res["products_count"]) >= 16

    settings = Settings(
        app_env="production",
        database_url=db_url,
        gemini_enabled=False,
        gemini_api_key=None,
        serve_frontend_dist=False,
        hsts_enabled=True,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        live = client.get("/api/v1/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "alive"

        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        rdata = ready.json()
        assert rdata["status"] == "ready"
        assert rdata["database"]["status"] == "connected"
        assert rdata["deterministic_core"] == "available"
        assert rdata["ai_status"] == "fallback_only"

        # OpenAPI docs disabled in production
        assert client.get("/api/docs").status_code == 404

        # Security headers including CSP and HSTS
        assert "default-src 'self'" in ready.headers["Content-Security-Policy"]
        assert "max-age=31536000" in ready.headers["Strict-Transport-Security"]

        # Production cookies carry Secure + HttpOnly (session) + SameSite=lax
        hh = client.get("/api/v1/household")
        assert hh.status_code == 200
        set_cookies = hh.headers.get_list("set-cookie")
        session_cookie_hdr = next(c for c in set_cookies if f"{SESSION_COOKIE_NAME}=" in c)
        assert "HttpOnly" in session_cookie_hdr
        assert "Secure" in session_cookie_hdr
        assert "SameSite=lax" in session_cookie_hdr


def test_single_origin_spa_serving_and_api_404_isolation(tmp_path: Path):
    dist_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if not (dist_dir / "index.html").is_file():
        dist_dir = tmp_path / "dist"
        (dist_dir / "assets").mkdir(parents=True, exist_ok=True)
        (dist_dir / "index.html").write_text(
            '<!doctype html><html><body><div id="root"></div></body></html>',
            encoding="utf-8",
        )
        (dist_dir / "manifest.webmanifest").write_text(
            '{"name":"Rashan360 AI"}',
            encoding="utf-8",
        )
        (dist_dir / "sw.js").write_text("// test sw\n", encoding="utf-8")

    db_file = tmp_path / "spa_check.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    init_production_database(db_url)

    settings = Settings(
        app_env="production",
        database_url=db_url,
        serve_frontend_dist=True,
        frontend_dist_dir=str(dist_dir),
    )
    app = create_app(settings)
    with TestClient(app) as client:
        for route in [
            "/",
            "/rescue",
            "/haqcheck",
            "/kiryana",
            "/compare",
            "/prices",
            "/assistant",
            "/settings",
        ]:
            resp = client.get(route)
            assert resp.status_code == 200, f"Route {route} failed"
            assert "text/html" in resp.headers.get("content-type", "")
            assert "<div id=\"root\">" in resp.text

        # PWA manifest & service worker served directly with no-cache
        manifest = client.get("/manifest.webmanifest")
        assert manifest.status_code == 200
        assert manifest.headers.get("Cache-Control") == "no-cache"

        sw = client.get("/sw.js")
        assert sw.status_code == 200
        assert sw.headers.get("Cache-Control") == "no-cache"

        # Unknown /api/* routes MUST return JSON 404, NEVER index.html
        missing_api = client.get("/api/v1/nonexistent-endpoint")
        assert missing_api.status_code == 404
        assert "application/json" in missing_api.headers.get("content-type", "")
        assert missing_api.json()["error"]["code"] in ("not_found", "http_error")


def test_ai_rate_limiting_enforces_http_429(tmp_path: Path):
    db_file = tmp_path / "ratelimit.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    init_production_database(db_url)

    settings = Settings(
        app_env="test",
        database_url=db_url,
        gemini_enabled=False,
        adk_enabled=False,
        ai_rate_limit_per_minute=2,
        ai_ip_rate_limit_per_minute=10,
        trust_proxy_headers=False,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        client.get("/api/v1/household")
        csrf = client.cookies.get(CSRF_COOKIE_NAME)
        headers = {"X-CSRF-Token": csrf}

        r1 = client.post(
            "/api/v1/assistant/conversations",
            json={"title": "Rate limit test 1"},
            headers=headers,
        )
        r2 = client.post(
            "/api/v1/assistant/conversations",
            json={"title": "Rate limit test 2"},
            headers=headers,
        )
        r3 = client.post(
            "/api/v1/assistant/conversations",
            json={"title": "Rate limit test 3"},
            headers=headers,
        )
        assert r1.status_code != 429
        assert r2.status_code != 429
        assert r3.status_code == 429
        assert int(r3.headers["Retry-After"]) >= 1
        assert r3.json()["error"]["code"] == "rate_limit_exceeded"


def test_sqlite_persistence_across_app_restart_and_idempotent_init(tmp_path: Path):
    db_file = tmp_path / "persistent_vol.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    first_init = init_production_database(db_url)

    settings = Settings(
        app_env="test",
        database_url=db_url,
        gemini_enabled=False,
        adk_enabled=False,
    )

    # Lifecycle 1: create household, budget PKR 25,000 / spent 18,500, confirm purchase PKR 3,590
    app1 = create_app(settings)
    with TestClient(app1) as c1:
        hh = c1.get("/api/v1/household")
        assert hh.status_code == 200
        session_val = c1.cookies.get(SESSION_COOKIE_NAME)
        csrf_val = c1.cookies.get(CSRF_COOKIE_NAME)
        assert session_val and csrf_val
        hdrs = {"X-CSRF-Token": csrf_val}

        b = c1.post(
            "/api/v1/budget",
            json={
                "allocated_budget_minor": 2_500_000,
                "opening_spending_minor": 1_850_000,
                "cycle_start_date": "2026-12-01",
                "reset_date": "2026-12-31",
            },
            headers=hdrs,
        )
        assert b.status_code in (200, 201)
        assert b.json()["remaining_budget_minor"] == 650_000

        p = c1.post(
            "/api/v1/purchases",
            json={
                "confirmed_total_minor": 359_000,
                "idempotency_key": "persist-restart-key-1",
                "items": [],
            },
            headers=hdrs,
        )
        assert p.status_code in (200, 201)

    # Simulate container restart: re-run idempotent init_production_database()
    second_init = init_production_database(db_url)
    assert second_init["cities_count"] == first_init["cities_count"]
    assert second_init["products_count"] == first_init["products_count"]

    # Lifecycle 2: verify budget balance & purchase history survived intact
    app2 = create_app(settings)
    with TestClient(app2) as c2:
        c2.cookies.set(SESSION_COOKIE_NAME, session_val)
        c2.cookies.set(CSRF_COOKIE_NAME, csrf_val)
        b2 = c2.get("/api/v1/budget")
        assert b2.status_code == 200
        assert b2.json()["remaining_budget_minor"] == 291_000  # 6500 - 3590 = 2910.00 PKR

        purchases = c2.get("/api/v1/purchases")
        assert purchases.status_code == 200
        assert len(purchases.json()) == 1
        assert purchases.json()[0]["idempotency_key"] == "persist-restart-key-1"


def test_public_buildathon_demo_restrictions_and_global_ai_limit(tmp_path: Path):
    db_file = tmp_path / "demo_guards.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    init_production_database(db_url)

    settings = Settings(
        app_env="production",
        database_url=db_url,
        gemini_enabled=False,
        adk_enabled=False,
        public_buildathon_demo=True,
        ai_rate_limit_per_minute=10,
        ai_ip_rate_limit_per_minute=10,
        ai_global_rate_limit_per_minute=3,
        ai_global_daily_limit=10,
    )
    app = create_app(settings)
    with (
        TestClient(app, base_url="https://testserver") as c1,
        TestClient(app, base_url="https://testserver") as c2,
    ):
        # /api/v1/version exposes public_buildathon_demo=True
        v = c1.get("/api/v1/version")
        assert v.status_code == 200
        assert v.json()["public_buildathon_demo"] is True

        # Unrelated image renamed to an approved sample filename + spoofed header MUST be blocked (403)
        c1.get("/api/v1/household")
        csrf1 = c1.cookies.get(CSRF_COOKIE_NAME)
        fake_png = b"\x89PNG\r\n\x1a\nfake-unrelated-receipt-bytes-not-approved"
        blocked = c1.post(
            "/api/v1/haqcheck/extract",
            files={"file": ("sample_printed_receipt.png", fake_png, "image/png")},
            data={"consent_granted": "true"},
            headers={"X-CSRF-Token": csrf1, "X-Synthetic-Sample": "true"},
        )
        assert blocked.status_code == 403
        assert "demo_privacy_restriction" in blocked.json()["error"]["message"]

        # Global AI limit cannot be bypassed by opening a second anonymous session
        c2.get("/api/v1/household")
        csrf2 = c2.cookies.get(CSRF_COOKIE_NAME)
        r1 = c1.post(
            "/api/v1/assistant/conversations",
            json={"title": "Session 1"},
            headers={"X-CSRF-Token": csrf1},
        )
        r2 = c2.post(
            "/api/v1/assistant/conversations",
            json={"title": "Session 2"},
            headers={"X-CSRF-Token": csrf2},
        )
        r3 = c2.post(
            "/api/v1/assistant/conversations",
            json={"title": "Session 2 exceeds global"},
            headers={"X-CSRF-Token": csrf2},
        )
        assert r1.status_code != 429
        assert r2.status_code != 429
        assert r3.status_code == 429
        assert r3.json()["error"]["code"] == "rate_limit_exceeded"

