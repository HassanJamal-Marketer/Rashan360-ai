"""Pydantic response schemas for Phase 1 system endpoints."""

from typing import Literal

from pydantic import BaseModel, Field


class DatabaseHealth(BaseModel):
    """Database connectivity details."""

    status: Literal["connected", "disconnected"]
    dialect: str


class HealthResponse(BaseModel):
    """Response model for GET /api/v1/health."""

    status: Literal["ok", "degraded"]
    service: str
    database: DatabaseHealth
    timestamp: str


class VersionResponse(BaseModel):
    """Response model for GET /api/v1/version."""

    app_name: str
    version: str
    environment: str
    public_buildathon_demo: bool = False


class AIStatusResponse(BaseModel):
    """Non-sensitive response model for GET /api/v1/ai/status."""

    enabled: bool = True
    configured: bool
    provider: Literal["google-genai"] = "google-genai"
    model: str
    fallback_model: str
    sdk_version: str
    multimodal_available: bool = False
    availability: Literal[
        "NOT_CONFIGURED",
        "DISABLED",
        "CONFIGURED_NOT_VERIFIED",
        "AVAILABLE",
        "QUOTA_EXCEEDED",
        "TEMPORARILY_UNAVAILABLE",
        "MODEL_UNAVAILABLE",
    ] = "NOT_CONFIGURED"
    last_successful_test_at: str | None = None
    manual_fallback_available: bool = True


class ErrorDetail(BaseModel):
    """Standardized error envelope."""

    code: str = Field(..., description="Machine-readable error code")
    message: str = Field(..., description="Human-readable safe error message")


class ErrorResponse(BaseModel):
    """Top-level API error response."""

    error: ErrorDetail
