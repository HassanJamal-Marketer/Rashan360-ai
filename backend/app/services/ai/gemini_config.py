"""Non-sensitive Gemini runtime configuration and availability state tracking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import google.genai as genai

from app.config import Settings

AIAvailabilityState = Literal[
    "NOT_CONFIGURED",
    "DISABLED",
    "CONFIGURED_NOT_VERIFIED",
    "AVAILABLE",
    "QUOTA_EXCEEDED",
    "TEMPORARILY_UNAVAILABLE",
    "MODEL_UNAVAILABLE",
]


@dataclass(frozen=True)
class GeminiRuntimeConfig:
    """Resolved non-sensitive AI runtime settings and resource guardrails."""

    enabled: bool
    api_key_configured: bool
    model: str
    fallback_model: str
    sdk_version: str
    max_file_size_bytes: int
    max_images_per_request: int
    max_extracted_items: int
    max_output_tokens: int
    request_timeout_seconds: int
    max_concurrent_requests: int
    rate_limit_per_minute: int
    max_retries: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "GeminiRuntimeConfig":
        has_key = (
            settings.gemini_api_key is not None
            and bool(settings.gemini_api_key.get_secret_value().strip())
        )
        return cls(
            enabled=bool(settings.gemini_enabled),
            api_key_configured=has_key,
            model=(settings.gemini_model or "gemini-3.5-flash-lite").strip(),
            fallback_model=(settings.gemini_fallback_model or "gemini-3.1-flash-lite").strip(),
            sdk_version=getattr(genai, "__version__", "unknown"),
            max_file_size_bytes=max(1024, int(settings.ai_max_file_size_bytes)),
            max_images_per_request=max(1, int(settings.ai_max_images_per_request)),
            max_extracted_items=max(1, int(settings.ai_max_extracted_items)),
            max_output_tokens=max(256, int(settings.ai_max_output_tokens)),
            request_timeout_seconds=max(5, int(settings.ai_request_timeout_seconds)),
            max_concurrent_requests=max(1, int(settings.ai_max_concurrent_requests)),
            rate_limit_per_minute=max(1, int(settings.ai_rate_limit_per_minute)),
            max_retries=max(0, min(3, int(settings.ai_max_retries))),
        )


@dataclass(frozen=True)
class GeminiStatusSnapshot:
    """Safe, non-sensitive AI configuration & availability status payload."""

    enabled: bool
    configured: bool
    provider: Literal["google-genai"]
    model: str
    fallback_model: str
    sdk_version: str
    multimodal_available: bool
    availability: AIAvailabilityState
    last_successful_test_at: str | None
    manual_fallback_available: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "configured": self.configured,
            "provider": self.provider,
            "model": self.model,
            "fallback_model": self.fallback_model,
            "sdk_version": self.sdk_version,
            "multimodal_available": self.multimodal_available,
            "availability": self.availability,
            "last_successful_test_at": self.last_successful_test_at,
            "manual_fallback_available": self.manual_fallback_available,
        }


class GeminiAvailabilityTracker:
    """In-memory operational tracker (stores metadata only; never secrets or raw payloads)."""

    def __init__(self) -> None:
        self._last_success_at: datetime | None = None
        self._last_availability: AIAvailabilityState | None = None

    def record_success(self, at: datetime) -> None:
        self._last_success_at = at
        self._last_availability = "AVAILABLE"

    def record_failure(self, state: AIAvailabilityState) -> None:
        self._last_availability = state

    def compute_status(self, cfg: GeminiRuntimeConfig) -> GeminiStatusSnapshot:
        if not cfg.enabled:
            availability: AIAvailabilityState = "DISABLED"
            multimodal = False
        elif not cfg.api_key_configured:
            availability = "NOT_CONFIGURED"
            multimodal = False
        elif self._last_availability is not None:
            availability = self._last_availability
            multimodal = availability in {"AVAILABLE", "CONFIGURED_NOT_VERIFIED"}
        else:
            availability = "CONFIGURED_NOT_VERIFIED"
            multimodal = True

        return GeminiStatusSnapshot(
            enabled=cfg.enabled,
            configured=cfg.api_key_configured,
            provider="google-genai",
            model=cfg.model,
            fallback_model=cfg.fallback_model,
            sdk_version=cfg.sdk_version,
            multimodal_available=multimodal,
            availability=availability,
            last_successful_test_at=(
                self._last_success_at.isoformat() if self._last_success_at else None
            ),
            manual_fallback_available=True,
        )
