"""Typed environment configuration for Rashan360 AI backend."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and backend/.env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="Rashan360 AI")
    app_env: Literal["development", "test", "staging", "production"] = Field(
        default="development"
    )
    app_version: str = Field(default="0.1.0")
    database_url: str = Field(default="sqlite:///./rashan360.db")
    cors_origins: str = Field(
        default="http://127.0.0.1:5173,http://localhost:5173"
    )
    log_level: str = Field(default="INFO")

    # Gemini / Google ADK (stored strictly in backend/.env; never exposed to frontend)
    gemini_enabled: bool = Field(default=True)
    gemini_api_key: SecretStr | None = Field(default=None)
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_fallback_model: str = Field(default="gemini-3.1-flash-lite")

    # AI cost, upload, and resource control limits
    ai_max_file_size_bytes: int = Field(default=10 * 1024 * 1024)
    ai_max_images_per_request: int = Field(default=1)
    ai_max_extracted_items: int = Field(default=100)
    ai_max_output_tokens: int = Field(default=4096)
    ai_request_timeout_seconds: int = Field(default=45)
    ai_max_concurrent_requests: int = Field(default=3)
    ai_rate_limit_per_minute: int = Field(default=15)
    ai_ip_rate_limit_per_minute: int = Field(default=30)
    ai_global_rate_limit_per_minute: int = Field(default=60)
    ai_global_daily_limit: int = Field(default=500)
    ai_max_retries: int = Field(default=1)

    # Production deployment, reverse-proxy, and single-origin SPA serving
    serve_frontend_dist: bool = Field(default=False)
    frontend_dist_dir: str = Field(default="../frontend/dist")
    trust_proxy_headers: bool = Field(default=False)
    hsts_enabled: bool = Field(default=False)
    public_buildathon_demo: bool = Field(default=False)

    # Phase 9: Google ADK agent orchestration settings
    adk_enabled: bool = Field(default=True)
    adk_model: str = Field(default="gemini-3.5-flash-lite")
    adk_max_tool_calls: int = Field(default=10)
    adk_max_turns: int = Field(default=5)
    adk_request_timeout_seconds: int = Field(default=60)
    adk_max_input_chars: int = Field(default=2000)

    demo_mode: bool = Field(default=False)

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
