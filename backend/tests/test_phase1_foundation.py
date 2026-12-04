"""Phase 1 backend automated tests using an isolated temporary SQLite database."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import check_database_connection, create_db_engine
from app.main import create_app


@pytest.fixture()
def isolated_settings(tmp_path: Path) -> Settings:
    """Create isolated test settings backed by a temporary SQLite file."""
    db_file = tmp_path / "test_rashan360.db"
    return Settings(
        _env_file=None,
        app_name="Rashan360 AI",
        app_env="test",
        app_version="0.1.0-test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        cors_origins="http://127.0.0.1:5173,http://localhost:5173",
        log_level="WARNING",
        demo_mode=False,
    )


@pytest.fixture()
def client(isolated_settings: Settings):
    """Return a FastAPI TestClient wired to an isolated test database."""
    app = create_app(isolated_settings)
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    """GET /api/v1/health reports real backend and SQLite connectivity."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "Rashan360 AI"
    assert body["database"]["status"] == "connected"
    assert body["database"]["dialect"] == "sqlite"
    assert "timestamp" in body


def test_version_endpoint(client: TestClient) -> None:
    """GET /api/v1/version returns non-sensitive application metadata."""
    response = client.get("/api/v1/version")
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "app_name": "Rashan360 AI",
        "version": "0.1.0-test",
        "environment": "test",
        "public_buildathon_demo": False,
    }
    assert "gemini_api_key" not in body


def test_database_connectivity(tmp_path: Path) -> None:
    """Database connectivity probe succeeds on valid SQLite DB and fails cleanly on invalid URL."""
    valid_db = tmp_path / "connectivity_check.db"
    engine = create_db_engine(f"sqlite:///{valid_db.as_posix()}")
    try:
        connected, detail = check_database_connection(engine)
        assert connected is True
        assert detail == "connected"
    finally:
        engine.dispose()

    bad_path = tmp_path / "nonexistent_dir" / "nested" / "bad.db"
    bad_engine = create_db_engine(f"sqlite:///{bad_path.as_posix()}")
    try:
        connected, detail = check_database_connection(bad_engine)
        assert connected is False
        assert detail == "connection_error"
    finally:
        bad_engine.dispose()


def test_configuration_defaults_without_gemini_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings initialize cleanly for Phase 1 without requiring a Gemini API key."""
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_ENABLED", raising=False)
    settings = Settings(_env_file=None)
    assert settings.app_name == "Rashan360 AI"
    assert settings.app_env == "development"
    assert settings.app_version == "0.1.0"
    assert settings.gemini_api_key is None
    assert settings.demo_mode is False
    assert "http://127.0.0.1:5173" in settings.cors_origin_list


def test_unknown_route_returns_standard_error(client: TestClient) -> None:
    """Unknown API routes return 404 with the centralized error envelope."""
    response = client.get("/api/v1/nonexistent-endpoint")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert "/api/v1/nonexistent-endpoint" in body["error"]["message"]
