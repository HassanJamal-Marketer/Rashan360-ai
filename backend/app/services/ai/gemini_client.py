"""Dependency-injectable Gemini multimodal client using the official google-genai SDK.

Uses the current Interactions API (`client.interactions.create(...)`) with multimodal
base64 image blocks and JSON Schema `response_format` structured output.
Includes concurrency limiting, per-session rate limiting, bounded retries, and safe
operational metrics (never logging secrets or raw private documents).
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Protocol

import google.genai as genai

from app.config import Settings
from app.models.base import utcnow
from app.services.ai.ai_error_handler import (
    AIOperationMetric,
    GeminiServiceError,
    classify_gemini_exception,
)
from app.services.ai.gemini_config import (
    GeminiAvailabilityTracker,
    GeminiRuntimeConfig,
    GeminiStatusSnapshot,
)


class GeminiNotConfiguredError(GeminiServiceError):
    """Raised when a Gemini API call is attempted without a configured/enabled key."""

    def __init__(self, message: str = "Gemini API key is not configured in backend/.env.") -> None:
        super().__init__(
            "AI_NOT_CONFIGURED",
            message,
            http_status=503,
            availability_state="NOT_CONFIGURED",
            retryable=False,
        )


@dataclass(frozen=True)
class GeminiTextResult:
    """Structured result from a Gemini text or multimodal interaction."""

    text: str
    model_used: str
    interaction_id: str | None
    status: str | None
    duration_ms: int = 0
    usage: dict[str, int] | None = None


class MultimodalExtractionProvider(Protocol):
    """Protocol for dependency injection in mocked vs. genuine Gemini tests."""

    def get_status_snapshot(self) -> GeminiStatusSnapshot: ...

    def extract_structured_from_image(
        self,
        *,
        image_base64: str,
        mime_type: str,
        system_instruction: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        request_type: str,
        session_key: str,
    ) -> GeminiTextResult: ...


class _SessionRateLimiter:
    """Simple sliding-window per-session rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check_and_record(self, session_key: str, max_per_minute: int) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._buckets.setdefault(session_key, deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_per_minute:
                raise GeminiServiceError(
                    "AI_RATE_LIMITED",
                    "AI extraction rate limit reached for this session. Please wait a minute or use manual entry.",
                    http_status=429,
                    retryable=True,
                )
            q.append(now)


_SHARED_TRACKER = GeminiAvailabilityTracker()
_SHARED_RATE_LIMITER = _SessionRateLimiter()
_SHARED_METRICS: deque[AIOperationMetric] = deque(maxlen=200)


_UNSUPPORTED_SCHEMA_KEYS = {
    "maxLength",
    "minLength",
    "maxItems",
    "minItems",
    "minimum",
    "maximum",
    "default",
    "title",
    "additionalProperties",
}


def _simplify_schema_for_gemini(node: Any) -> Any:
    """Strip FSM-exploding length/bound constraints for Gemini serving; local Pydantic still enforces them."""
    if isinstance(node, dict):
        cleaned: dict[str, Any] = {}
        for k, v in node.items():
            if k in _UNSUPPORTED_SCHEMA_KEYS:
                continue
            cleaned[k] = _simplify_schema_for_gemini(v)
        return cleaned
    if isinstance(node, list):
        return [_simplify_schema_for_gemini(item) for item in node]
    return node


class GeminiClientService:
    """Backend-only Gemini client supporting text and multimodal structured extraction."""

    def __init__(
        self,
        settings: Settings,
        *,
        tracker: GeminiAvailabilityTracker | None = None,
        rate_limiter: _SessionRateLimiter | None = None,
    ) -> None:
        self._settings = settings
        self._cfg = GeminiRuntimeConfig.from_settings(settings)
        self._tracker = tracker or _SHARED_TRACKER
        self._rate_limiter = rate_limiter or _SHARED_RATE_LIMITER
        self._semaphore = threading.BoundedSemaphore(self._cfg.max_concurrent_requests)

    @property
    def config(self) -> GeminiRuntimeConfig:
        return self._cfg

    @property
    def primary_model(self) -> str:
        return self._cfg.model

    @property
    def fallback_model(self) -> str:
        return self._cfg.fallback_model

    def is_configured(self) -> bool:
        return self._cfg.api_key_configured

    def get_status_snapshot(self) -> GeminiStatusSnapshot:
        return self._tracker.compute_status(self._cfg)

    def get_status(self) -> dict[str, Any]:
        return self.get_status_snapshot().to_dict()

    def _build_client(self) -> genai.Client:
        if not self._cfg.enabled:
            raise GeminiServiceError(
                "AI_DISABLED",
                "Gemini AI extraction is disabled by server configuration. Manual entry remains available.",
                http_status=503,
                availability_state="DISABLED",
                retryable=False,
            )
        if not self._cfg.api_key_configured or self._settings.gemini_api_key is None:
            raise GeminiNotConfiguredError()
        return genai.Client(api_key=self._settings.gemini_api_key.get_secret_value())

    @staticmethod
    def _extract_usage(interaction: Any) -> dict[str, int] | None:
        usage = getattr(interaction, "usage", None)
        if usage is None:
            return None
        out: dict[str, int] = {}
        for attr, key in (
            ("total_input_tokens", "input_tokens"),
            ("total_output_tokens", "output_tokens"),
            ("total_tokens", "total_tokens"),
        ):
            val = getattr(usage, attr, None)
            if isinstance(val, int):
                out[key] = val
        return out or None

    def _record_metric(
        self,
        *,
        request_type: str,
        model: str,
        duration_ms: int,
        success: bool,
        error_code: Any = None,
        usage: dict[str, int] | None = None,
    ) -> None:
        _SHARED_METRICS.append(
            AIOperationMetric(
                request_type=request_type,
                model=model,
                duration_ms=duration_ms,
                success=success,
                error_code=error_code,
                input_tokens=usage.get("input_tokens") if usage else None,
                output_tokens=usage.get("output_tokens") if usage else None,
                total_tokens=usage.get("total_tokens") if usage else None,
            )
        )

    def generate_text(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
        model: str | None = None,
        allow_fallback: bool = True,
    ) -> GeminiTextResult:
        """Run a text interaction via the current Gemini Interactions API."""
        client = self._build_client()
        target_model = (model or self.primary_model).strip()
        models_to_try = [target_model]
        if allow_fallback and self.fallback_model and self.fallback_model != target_model:
            models_to_try.append(self.fallback_model)

        last_err: GeminiServiceError | None = None
        for idx, candidate in enumerate(models_to_try):
            t0 = time.perf_counter()
            kwargs: dict[str, Any] = {
                "model": candidate,
                "input": prompt,
                "generation_config": {
                    "max_output_tokens": self._cfg.max_output_tokens,
                    "temperature": 0.1,
                },
            }
            if system_instruction:
                kwargs["system_instruction"] = system_instruction
            try:
                interaction = client.interactions.create(**kwargs)
                dt_ms = int((time.perf_counter() - t0) * 1000)
                usage = self._extract_usage(interaction)
                self._tracker.record_success(utcnow())
                self._record_metric(
                    request_type="text",
                    model=candidate,
                    duration_ms=dt_ms,
                    success=True,
                    usage=usage,
                )
                return GeminiTextResult(
                    text=(interaction.output_text or "").strip(),
                    model_used=getattr(interaction, "model", None) or candidate,
                    interaction_id=getattr(interaction, "id", None),
                    status=getattr(interaction, "status", None),
                    duration_ms=dt_ms,
                    usage=usage,
                )
            except Exception as exc:  # noqa: BLE001
                dt_ms = int((time.perf_counter() - t0) * 1000)
                classified = classify_gemini_exception(exc)
                if classified.availability_state:
                    self._tracker.record_failure(classified.availability_state)
                self._record_metric(
                    request_type="text",
                    model=candidate,
                    duration_ms=dt_ms,
                    success=False,
                    error_code=classified.code,
                )
                last_err = classified
                if not classified.retryable or idx == len(models_to_try) - 1:
                    raise classified from exc

        assert last_err is not None
        raise last_err

    def extract_structured_from_image(
        self,
        *,
        image_base64: str,
        mime_type: str,
        system_instruction: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        request_type: str,
        session_key: str,
    ) -> GeminiTextResult:
        """Send a sanitized base64 image to Gemini Interactions API with strict JSON schema output."""
        self._rate_limiter.check_and_record(session_key, self._cfg.rate_limit_per_minute)
        client = self._build_client()

        acquired = self._semaphore.acquire(timeout=5)
        if not acquired:
            raise GeminiServiceError(
                "AI_TEMPORARILY_UNAVAILABLE",
                "Too many concurrent AI extraction requests. Please retry in a moment or use manual entry.",
                http_status=503,
                availability_state="TEMPORARILY_UNAVAILABLE",
                retryable=True,
            )

        try:
            models_to_try = [self.primary_model]
            if (
                self._cfg.max_retries > 0
                and self.fallback_model
                and self.fallback_model != self.primary_model
            ):
                models_to_try.append(self.fallback_model)

            input_blocks = [
                {"type": "text", "text": user_prompt},
                {"type": "image", "data": image_base64, "mime_type": mime_type},
            ]

            gemini_schema = _simplify_schema_for_gemini(json_schema)

            last_err: GeminiServiceError | None = None
            for idx, candidate in enumerate(models_to_try):
                t0 = time.perf_counter()
                try:
                    interaction = client.interactions.create(
                        model=candidate,
                        system_instruction=system_instruction,
                        input=input_blocks,
                        response_format=gemini_schema,
                        generation_config={
                            "max_output_tokens": self._cfg.max_output_tokens,
                            "temperature": 0.0,
                        },
                    )
                    dt_ms = int((time.perf_counter() - t0) * 1000)
                    usage = self._extract_usage(interaction)
                    self._tracker.record_success(utcnow())
                    self._record_metric(
                        request_type=request_type,
                        model=candidate,
                        duration_ms=dt_ms,
                        success=True,
                        usage=usage,
                    )
                    return GeminiTextResult(
                        text=(interaction.output_text or "").strip(),
                        model_used=getattr(interaction, "model", None) or candidate,
                        interaction_id=getattr(interaction, "id", None),
                        status=getattr(interaction, "status", None),
                        duration_ms=dt_ms,
                        usage=usage,
                    )
                except Exception as exc:  # noqa: BLE001
                    dt_ms = int((time.perf_counter() - t0) * 1000)
                    classified = classify_gemini_exception(exc)
                    if classified.availability_state:
                        self._tracker.record_failure(classified.availability_state)
                    self._record_metric(
                        request_type=request_type,
                        model=candidate,
                        duration_ms=dt_ms,
                        success=False,
                        error_code=classified.code,
                    )
                    last_err = classified
                    if not classified.retryable or idx == len(models_to_try) - 1:
                        raise classified from exc

            assert last_err is not None
            raise last_err
        finally:
            self._semaphore.release()
