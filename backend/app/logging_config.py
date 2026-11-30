"""Structured, safe logging configuration for Rashan360 AI."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "gemini_api_key",
        "authorization",
        "password",
        "secret",
        "token",
        "receipt_raw",
        "receipt_image",
    }
)


class SafeJsonFormatter(logging.Formatter):
    """Emit structured JSON logs while redacting sensitive fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_context = getattr(record, "context", None)
        if isinstance(extra_context, dict):
            payload["context"] = {
                key: ("[REDACTED]" if key.lower() in SENSITIVE_KEYS else value)
                for key, value in extra_context.items()
            }
        return json.dumps(payload, default=str)


def configure_logging(level_name: str = "INFO") -> None:
    """Configure root logger with safe structured output."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(SafeJsonFormatter())

    root_logger = logging.getLogger("rashan360")
    root_logger.setLevel(level)
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.propagate = False
