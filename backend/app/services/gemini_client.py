"""Backwards-compatible re-export of the Phase 8 GeminiClientService."""

from app.services.ai.gemini_client import (
    GeminiClientService,
    GeminiNotConfiguredError,
    GeminiTextResult,
)

__all__ = [
    "GeminiClientService",
    "GeminiNotConfiguredError",
    "GeminiTextResult",
]
