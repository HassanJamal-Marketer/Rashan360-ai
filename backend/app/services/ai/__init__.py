"""Gemini multimodal AI integration package for Rashan360 AI (Phase 8)."""

from app.services.ai.ai_error_handler import (
    AIErrorCode,
    AIOperationMetric,
    GeminiServiceError,
    classify_gemini_exception,
)
from app.services.ai.gemini_config import (
    AIAvailabilityState,
    GeminiRuntimeConfig,
    GeminiStatusSnapshot,
)
from app.services.ai.upload_validator import (
    ImageUploadError,
    ValidatedImagePayload,
    validate_and_sanitize_image,
)

__all__ = [
    "AIAvailabilityState",
    "AIErrorCode",
    "AIOperationMetric",
    "GeminiRuntimeConfig",
    "GeminiServiceError",
    "GeminiStatusSnapshot",
    "ImageUploadError",
    "ValidatedImagePayload",
    "classify_gemini_exception",
    "validate_and_sanitize_image",
]
