"""System health and version endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.config import Settings
from app.db import check_database_connection, get_alembic_revision
from app.schemas.system import (
    AIStatusResponse,
    DatabaseHealth,
    HealthResponse,
    VersionResponse,
)
from app.services.gemini_client import GeminiClientService

router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Backend and database health check",
)
def get_health(request: Request) -> JSONResponse:
    """Report actual backend and SQLite database connectivity status."""
    engine = request.app.state.db_engine
    settings: Settings = request.app.state.settings
    is_connected, _ = check_database_connection(engine)

    payload = HealthResponse(
        status="ok" if is_connected else "degraded",
        service=settings.app_name,
        database=DatabaseHealth(
            status="connected" if is_connected else "disconnected",
            dialect=engine.dialect.name,
        ),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    http_status = (
        status.HTTP_200_OK if is_connected else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=http_status, content=payload.model_dump())


@router.get(
    "/health/live",
    summary="Container liveness probe",
)
def get_liveness(request: Request) -> JSONResponse:
    """Indicate the application process is alive and accepting requests."""
    settings: Settings = request.app.state.settings
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "status": "alive",
            "service": settings.app_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@router.get(
    "/health/ready",
    summary="Container readiness probe",
)
def get_readiness(request: Request) -> JSONResponse:
    """Verify database connectivity and schema readiness without failing on AI outage."""
    engine = request.app.state.db_engine
    settings: Settings = request.app.state.settings
    is_connected, db_detail = check_database_connection(engine)
    revision = get_alembic_revision(engine) if is_connected else None
    ai_service = GeminiClientService(settings)
    ai_configured = bool(ai_service.get_status().get("configured"))

    ready = is_connected
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "ready" if ready else "not_ready",
            "database": {
                "status": "connected" if is_connected else "disconnected",
                "detail": db_detail,
                "migration_revision": revision,
            },
            "deterministic_core": "available" if ready else "unavailable",
            "ai_status": "configured" if ai_configured else "fallback_only",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@router.get(
    "/version",
    response_model=VersionResponse,
    summary="Application version and environment metadata",
)
def get_version(request: Request) -> VersionResponse:
    """Return non-sensitive application identity, version, and environment."""
    settings: Settings = request.app.state.settings
    return VersionResponse(
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        public_buildathon_demo=settings.public_buildathon_demo,
    )


@router.get(
    "/ai/status",
    response_model=AIStatusResponse,
    summary="Non-sensitive Gemini AI configuration status",
)
def get_ai_status(request: Request) -> AIStatusResponse:
    """Return whether Gemini is configured and which model is active (never leaks keys)."""
    settings: Settings = request.app.state.settings
    service = GeminiClientService(settings)
    return AIStatusResponse(**service.get_status())
