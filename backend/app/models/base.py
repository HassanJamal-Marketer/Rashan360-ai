"""Shared model helpers for UUID primary keys and timezone-aware UTC timestamps."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone


def new_uuid() -> str:
    """Generate a lowercase UUID4 string for externally exposed private record IDs."""
    return str(uuid.uuid4())


def utcnow() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)
