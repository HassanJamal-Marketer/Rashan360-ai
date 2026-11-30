"""Source-specific freshness evaluation for Rashan360 price intelligence."""

from __future__ import annotations

from datetime import date

from app.utils.finance import karachi_today


def evaluate_freshness(
    observation_date: date | None,
    *,
    freshness_policy: str = "weekly",
    verification_status: str = "verified_official",
    reference_date: date | None = None,
) -> str:
    """Return one of: current_for_source, aging, stale, unavailable, not_configured, verification_required."""
    if verification_status in {"candidate", "unaudited", "official_pending_phase4"}:
        return "not_configured"
    if observation_date is None:
        return "unavailable"
    if verification_status == "unverified":
        return "verification_required"

    today = reference_date or karachi_today()
    age_days = max(0, (today - observation_date).days)

    if freshness_policy == "weekly":
        if age_days <= 10:
            return "current_for_source"
        if age_days <= 21:
            return "aging"
        return "stale"

    # Daily / notification cadence
    if age_days <= 3:
        return "current_for_source"
    if age_days <= 10:
        return "aging"
    return "stale"
