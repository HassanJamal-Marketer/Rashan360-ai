"""FastAPI application entry point for Rashan360 AI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_v1_router
from app.config import Settings, get_settings
from app.db import create_db_engine, create_session_factory
from app.logging_config import configure_logging
from app.schemas.system import ErrorDetail, ErrorResponse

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

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-CSRF-Token"],
    )

    PRIVATE_API_PREFIXES = (
        "/api/v1/household",
        "/api/v1/planner",
        "/api/v1/haqcheck",
        "/api/v1/quotations",
        "/api/v1/assistant",
        "/api/v1/adaptive",
        "/api/v1/notifications",
        "/api/v1/analytics/baskets",
        "/api/v1/analytics/spending",
        "/api/v1/analytics/budget",
        "/api/v1/analytics/purchasing-power",
        "/api/v1/analytics/insights",
    )

    @application.middleware("http")
    async def private_cache_control_middleware(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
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
    return application


app = create_app()
