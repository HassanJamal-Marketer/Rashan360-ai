"""FastAPI application entry point for Rashan360 AI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_v1_router
from app.config import BACKEND_DIR, Settings, get_settings
from app.db import create_db_engine, create_session_factory
from app.logging_config import configure_logging
from app.schemas.system import ErrorDetail, ErrorResponse
from app.security.rate_limit import (
    AI_RATE_LIMITED_PREFIXES,
    SlidingWindowRateLimiter,
    get_client_ip,
)
from app.security.session import SESSION_COOKIE_NAME

logger = logging.getLogger("rashan360.app")


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = custom_settings or get_settings()
    configure_logging(settings.log_level)

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        logger.info(
            "Starting Rashan360 AI backend",
            extra={
                "context": {
                    "app_name": settings.app_name,
                    "app_env": settings.app_env,
                    "version": settings.app_version,
                }
            },
        )
        # Recover any abandoned 'processing' outbox events after a restart
        try:
            from app.services.adaptive.event_processor import recover_stale_claims

            with session_factory() as db:
                recovered = recover_stale_claims(db)
                if recovered:
                    logger.info(
                        "Recovered stale household event claims on startup",
                        extra={"context": {"recovered_count": recovered}},
                    )
        except Exception:
            logger.debug("Skipping stale-claim recovery on startup", exc_info=True)
        try:
            yield
        finally:
            engine.dispose()
            logger.info("Shutting down Rashan360 AI backend")

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/api/docs" if settings.app_env != "production" else None,
        redoc_url="/api/redoc" if settings.app_env != "production" else None,
        lifespan=lifespan,
    )

    application.state.settings = settings
    application.state.db_engine = engine
    application.state.session_factory = session_factory
    ai_rate_limiter = SlidingWindowRateLimiter(window_seconds=60)
    ai_daily_limiter = SlidingWindowRateLimiter(window_seconds=86400)
    application.state.ai_rate_limiter = ai_rate_limiter
    application.state.ai_daily_limiter = ai_daily_limiter

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-CSRF-Token"],
    )

    PRIVATE_API_PREFIXES = (
        "/api/v1/household",
        "/api/v1/budget",
        "/api/v1/purchases",
        "/api/v1/pantry",
        "/api/v1/requirements",
        "/api/v1/planner",
        "/api/v1/haqcheck",
        "/api/v1/quotations",
        "/api/v1/compare",
        "/api/v1/assistant",
        "/api/v1/adaptive",
        "/api/v1/notifications",
        "/api/v1/analytics/baskets",
        "/api/v1/analytics/spending",
        "/api/v1/analytics/budget",
        "/api/v1/analytics/purchasing-power",
        "/api/v1/analytics/insights",
    )

    CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data:; "
        "connect-src 'self'; "
        "worker-src 'self'; "
        "manifest-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )

    @application.middleware("http")
    async def security_and_cache_headers_middleware(request: Request, call_next):
        import uuid as _uuid

        req_id = request.headers.get("X-Request-ID") or _uuid.uuid4().hex[:16]
        path = request.url.path

        # Public Buildathon demo privacy guard: restrict external AI image extraction to synthetic samples
        if (
            settings.public_buildathon_demo
            and request.method == "POST"
            and (
                path.startswith("/api/v1/haqcheck/extract")
                or path.startswith("/api/v1/haqcheck/quotation-extract")
            )
            and request.headers.get("X-Synthetic-Sample", "").lower() != "true"
        ):
            body = ErrorResponse(
                error=ErrorDetail(
                    code="demo_privacy_restriction",
                    message=(
                        "Public Buildathon demo restricts external AI image extraction to "
                        "supplied synthetic sample receipts. Use a built-in sample image."
                    ),
                )
            )
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content=body.model_dump(),
                headers={
                    "X-Request-ID": req_id,
                    "Cache-Control": "no-store, private, max-age=0",
                },
            )

        # Server-side per-session, per-IP, and global rate limiting for AI endpoints
        if request.method == "POST" and any(
            path.startswith(prefix) for prefix in AI_RATE_LIMITED_PREFIXES
        ):
            session_key = request.cookies.get(SESSION_COOKIE_NAME) or "anon"
            ip_key = get_client_ip(request, settings)
            allowed_sess, retry_sess = ai_rate_limiter.check_and_record(
                f"sess:{session_key}", settings.ai_rate_limit_per_minute
            )
            allowed_ip, retry_ip = ai_rate_limiter.check_and_record(
                f"ip:{ip_key}", settings.ai_ip_rate_limit_per_minute
            )
            allowed_glob, retry_glob = ai_rate_limiter.check_and_record(
                "global:min", settings.ai_global_rate_limit_per_minute
            )
            allowed_day, retry_day = ai_daily_limiter.check_and_record(
                "global:day", settings.ai_global_daily_limit
            )
            if not (allowed_sess and allowed_ip and allowed_glob and allowed_day):
                retry_after = max(retry_sess, retry_ip, retry_glob, retry_day, 1)
                body = ErrorResponse(
                    error=ErrorDetail(
                        code="rate_limit_exceeded",
                        message="Too many AI requests. Please wait a moment and try again.",
                    )
                )
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content=body.model_dump(),
                    headers={
                        "Retry-After": str(retry_after),
                        "X-Request-ID": req_id,
                        "Cache-Control": "no-store, private, max-age=0",
                    },
                )

        response = await call_next(request)

        # Correlation & standard defensive HTTP security headers
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        if settings.app_env == "production" or settings.hsts_enabled:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )

        if any(path.startswith(prefix) for prefix in PRIVATE_API_PREFIXES):
            response.headers["Cache-Control"] = "no-store, private, max-age=0"
            response.headers["Pragma"] = "no-cache"
        elif path.startswith("/api/v1/prices") or path.startswith("/api/v1/analytics/market") or path.startswith("/api/v1/catalog"):
            response.headers.setdefault("Cache-Control", "public, max-age=300")
        return response

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = "not_found" if exc.status_code == status.HTTP_404_NOT_FOUND else "http_error"
        message = (
            f"Route '{request.url.path}' not found."
            if exc.status_code == status.HTTP_404_NOT_FOUND
            else str(exc.detail)
        )
        body = ErrorResponse(error=ErrorDetail(code=code, message=message))
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @application.exception_handler(HTTPException)
    async def fastapi_http_exception_handler(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        body = ErrorResponse(
            error=ErrorDetail(code="http_error", message=str(exc.detail))
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        body = ErrorResponse(
            error=ErrorDetail(
                code="validation_error",
                message="Request validation failed.",
            )
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=body.model_dump(),
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error(
            "Unhandled backend exception",
            extra={
                "context": {
                    "path": request.url.path,
                    "method": request.method,
                    "error_type": type(exc).__name__,
                }
            },
        )
        body = ErrorResponse(
            error=ErrorDetail(
                code="internal_server_error",
                message="An unexpected error occurred.",
            )
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=body.model_dump(),
        )

    application.include_router(api_v1_router)

    # Single-origin production SPA serving (only when enabled & dist/ exists)
    if settings.serve_frontend_dist:
        dist_path = Path(settings.frontend_dist_dir)
        if not dist_path.is_absolute():
            dist_path = (BACKEND_DIR / dist_path).resolve()
        index_html = dist_path / "index.html"
        if index_html.is_file():
            resolved_dist = dist_path.resolve()

            @application.get("/{full_path:path}", include_in_schema=False)
            async def serve_spa_or_asset(full_path: str):
                # Never serve index.html for unknown /api/* endpoints
                if full_path == "api" or full_path.startswith("api/"):
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Route '/{full_path}' not found.",
                    )
                if full_path:
                    candidate = (resolved_dist / full_path).resolve()
                    if (
                        str(candidate).startswith(str(resolved_dist))
                        and candidate.is_file()
                    ):
                        headers = {}
                        if candidate.name in ("sw.js", "registerSW.js", "manifest.webmanifest"):
                            headers["Cache-Control"] = "no-cache"
                        elif "assets" in candidate.parts:
                            headers["Cache-Control"] = "public, max-age=31536000, immutable"
                        return FileResponse(candidate, headers=headers)
                return FileResponse(index_html, headers={"Cache-Control": "no-cache"})

    return application


app = create_app()
