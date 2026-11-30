"""System health and version endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.config import Settings
from app.db import check_database_connection
from app.schemas.system import DatabaseHealth, HealthResponse, VersionResponse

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
    )
