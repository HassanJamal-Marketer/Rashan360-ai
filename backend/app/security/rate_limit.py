"""In-memory sliding-window rate limiting for public AI endpoints."""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import Request

from app.config import Settings

AI_RATE_LIMITED_PREFIXES = (
    "/api/v1/assistant/conversations",
    "/api/v1/haqcheck/extract",
    "/api/v1/haqcheck/shelf/extract",
    "/api/v1/haqcheck/quotation-extract",
)


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter (60-second window)."""

    def __init__(self, window_seconds: int = 60) -> None:
        self._window = window_seconds
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check_and_record(self, key: str, limit: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if limit <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(self._window - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all rate-limit counters (useful in tests)."""
        with self._lock:
            self._buckets.clear()


def get_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP safely; only trust X-Forwarded-For when explicitly enabled."""
    if settings.trust_proxy_headers:
        xff = request.headers.get("X-Forwarded-For")
        if xff:
            first_ip = xff.split(",")[0].strip()
            if first_ip:
                return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"
