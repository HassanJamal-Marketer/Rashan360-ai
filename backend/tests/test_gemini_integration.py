"""Tests for backend-only Gemini API configuration and status reporting."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.gemini_client import GeminiClientService, GeminiNotConfiguredError


def _make_settings(tmp_path: Path, api_key: str | None = None) -> Settings:
    db_file = tmp_path / "test_gemini.db"
    return Settings(
        _env_file=None,
        app_name="Rashan360 AI",
        app_env="test",
        app_version="0.1.0-test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        cors_origins="http://127.0.0.1:5173",
        log_level="WARNING",
        demo_mode=False,
        gemini_enabled=True,
        gemini_api_key=api_key,
    )


def test_ai_status_unconfigured_and_no_secret_leak(tmp_path: Path) -> None:
    """GET /api/v1/ai/status reports configured=False cleanly when key is absent."""
    settings = _make_settings(tmp_path, api_key=None)
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.get("/api/v1/ai/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["configured"] is False
        assert body["provider"] == "google-genai"
        assert body["model"] == "gemini-3.5-flash-lite"
        assert body["fallback_model"] == "gemini-3.1-flash-lite"
        assert "gemini_api_key" not in body
        assert "api_key" not in body


def test_ai_status_configured_never_exposes_key(tmp_path: Path) -> None:
    """GET /api/v1/ai/status reports configured=True without ever leaking the secret."""
    dummy_secret = "TEST_SECRET_SHOULD_NEVER_APPEAR_IN_RESPONSE"
    settings = _make_settings(tmp_path, api_key=dummy_secret)
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.get("/api/v1/ai/status")
        assert resp.status_code == 200
        assert dummy_secret not in resp.text
        body = resp.json()
        assert body["configured"] is True
        assert body["model"] == "gemini-3.5-flash-lite"


def test_gemini_client_raises_when_unconfigured(tmp_path: Path) -> None:
    """GeminiClientService raises GeminiNotConfiguredError when no key is set."""
    settings = _make_settings(tmp_path, api_key=None)
    service = GeminiClientService(settings)
    assert service.is_configured() is False
    with pytest.raises(GeminiNotConfiguredError):
        service.generate_text("Hello")
