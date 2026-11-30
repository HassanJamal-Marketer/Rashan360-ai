"""Secure anonymous household session cookie and double-submit CSRF protection."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.base import utcnow
from app.models.household import Household, HouseholdPreference, HouseholdSession

SESSION_COOKIE_NAME = "rashan360_session"
CSRF_COOKIE_NAME = "rashan360_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"
SESSION_TTL_DAYS = 30
STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def hash_session_token(raw_token: str) -> str:
    """Hash opaque session token with SHA-256 before database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_db(request: Request):
    """FastAPI dependency yielding a managed SQLAlchemy session."""
    session_factory = request.app.state.session_factory
    db: Session = session_factory()
    try:
        yield db
    finally:
        db.close()


def _set_auth_cookies(
    response: Response,
    raw_session_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    is_prod = settings.app_env == "production"
    max_age = SESSION_TTL_DAYS * 24 * 60 * 60
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session_token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=is_prod,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def _ensure_session_and_household(
    request: Request,
    response: Response,
    db: Session,
) -> Household:
    """Resolve current anonymous session from HttpOnly cookie, or issue a new one."""
    settings: Settings = request.app.state.settings
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    now = utcnow()

    session_row: HouseholdSession | None = None
    if raw_token:
        token_digest = hash_session_token(raw_token)
        candidate = db.scalar(
            select(HouseholdSession).where(
                HouseholdSession.token_hash == token_digest,
                HouseholdSession.session_status == "active",
            )
        )
        if candidate is not None:
            expires_at = candidate.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at > now:
                session_row = candidate
            else:
                candidate.session_status = "expired"
                db.commit()

    if session_row is None:
        raw_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        session_row = HouseholdSession(
            token_hash=hash_session_token(raw_token),
            expires_at=now + timedelta(days=SESSION_TTL_DAYS),
            session_status="active",
        )
        db.add(session_row)
        db.flush()

        household = Household(
            session_id=session_row.id,
            household_label="My Household",
            city_id="lahore",
            household_size=4,
            preferred_language="en",
            preferred_currency="PKR",
        )
        db.add(household)
        db.flush()

        db.add(HouseholdPreference(household_id=household.id))
        db.commit()
        db.refresh(household)
        _set_auth_cookies(response, raw_token, csrf_token, settings)
        return household

    # Ensure CSRF cookie exists for existing session
    if not request.cookies.get(CSRF_COOKIE_NAME):
        _set_auth_cookies(response, raw_token, secrets.token_urlsafe(24), settings)

    household = db.scalar(
        select(Household).where(Household.session_id == session_row.id)
    )
    if household is None:
        household = Household(
            session_id=session_row.id,
            household_label="My Household",
            city_id="lahore",
            household_size=4,
            preferred_language="en",
            preferred_currency="PKR",
        )
        db.add(household)
        db.flush()
        db.add(HouseholdPreference(household_id=household.id))
        db.commit()
        db.refresh(household)

    return household


def require_csrf(request: Request) -> None:
    """Enforce double-submit CSRF token validation on state-changing household requests."""
    if request.method not in STATE_CHANGING_METHODS:
        return
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if (
        not cookie_token
        or not header_token
        or not hmac.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid CSRF token.",
        )


def get_current_household(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Household:
    """Resolve authenticated anonymous household and enforce CSRF on mutations."""
    if request.method in STATE_CHANGING_METHODS:
        require_csrf(request)
        raw_token = request.cookies.get(SESSION_COOKIE_NAME)
        if not raw_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Active household session required. Call GET /api/v1/household first.",
            )
    return _ensure_session_and_household(request, response, db)
