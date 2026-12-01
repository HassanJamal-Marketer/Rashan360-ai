"""Safe Gemini error classification and operational metadata tracking.

Never includes API keys, raw receipt images, or private household payloads in errors or metrics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.services.ai.gemini_config import AIAvailabilityState

AIErrorCode = Literal[
    "AI_NOT_CONFIGURED",
    "AI_DISABLED",
    "AI_QUOTA_EXCEEDED",
    "AI_MODEL_UNAVAILABLE",
    "AI_TEMPORARILY_UNAVAILABLE",
    "AI_TIMEOUT",
    "AI_RATE_LIMITED",
    "AI_INVALID_RESPONSE",
    "AI_SAFETY_BLOCKED",
    "AI_PROVIDER_ERROR",
]


@dataclass(frozen=True)
class AIOperationMetric:
    """Safe operational metadata only — never stores image bytes or private text."""

    request_type: str
    model: str
    duration_ms: int
    success: bool
    error_code: AIErrorCode | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class GeminiServiceError(RuntimeError):
    """Sanitized exception safe to surface to API callers."""

    def __init__(
        self,
        code: AIErrorCode,
        message: str,
        *,
        http_status: int = 502,
        availability_state: AIAvailabilityState | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.availability_state = availability_state
        self.retryable = retryable


def classify_gemini_exception(exc: Exception) -> GeminiServiceError:
    """Map raw SDK/network errors into safe, sanitized GeminiServiceError instances."""
    if isinstance(exc, GeminiServiceError):
        return exc

    raw = f"{type(exc).__name__}: {exc}".lower()

    if isinstance(exc, TimeoutError) or "timeout" in raw or "timed out" in raw:
        return GeminiServiceError(
            "AI_TIMEOUT",
            "The AI extraction service timed out. You can retry or enter the receipt manually.",
            http_status=504,
            availability_state="TEMPORARILY_UNAVAILABLE",
            retryable=True,
        )

    if "429" in raw or "resource_exhausted" in raw or "quota" in raw:
        return GeminiServiceError(
            "AI_QUOTA_EXCEEDED",
            "Gemini free-tier quota is temporarily exhausted. Please use manual entry or try again later.",
            http_status=429,
            availability_state="QUOTA_EXCEEDED",
            retryable=False,
        )

    if "503" in raw or "service_unavailable" in raw or "high demand" in raw or "overloaded" in raw:
        return GeminiServiceError(
            "AI_TEMPORARILY_UNAVAILABLE",
            "The AI extraction service is experiencing high demand. Please retry or use manual entry.",
            http_status=503,
            availability_state="TEMPORARILY_UNAVAILABLE",
            retryable=True,
        )

    if "404" in raw or "not_found" in raw or "model not found" in raw or "unsupported model" in raw:
        return GeminiServiceError(
            "AI_MODEL_UNAVAILABLE",
            "The configured Gemini model is currently unavailable. Manual entry remains available.",
            http_status=503,
            availability_state="MODEL_UNAVAILABLE",
            retryable=False,
        )

    if "safety" in raw or "blocked" in raw or "recitation" in raw:
        return GeminiServiceError(
            "AI_SAFETY_BLOCKED",
            "The document could not be processed by the AI safety filter. Please enter items manually.",
            http_status=422,
            availability_state="AVAILABLE",
            retryable=False,
        )

    if "401" in raw or "403" in raw or "api_key" in raw or "unauthenticated" in raw or "permission_denied" in raw:
        return GeminiServiceError(
            "AI_NOT_CONFIGURED",
            "Gemini API credentials could not be authenticated. Please check backend configuration or use manual entry.",
            http_status=503,
            availability_state="NOT_CONFIGURED",
            retryable=False,
        )

    return GeminiServiceError(
        "AI_PROVIDER_ERROR",
        "AI extraction could not be completed. Please review and enter the document manually.",
        http_status=502,
        availability_state="TEMPORARILY_UNAVAILABLE",
        retryable=False,
    )
