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


class ErrorDetail(BaseModel):
    """Standardized error envelope."""

    code: str = Field(..., description="Machine-readable error code")
    message: str = Field(..., description="Human-readable safe error message")


class ErrorResponse(BaseModel):
    """Top-level API error response."""

    error: ErrorDetail
