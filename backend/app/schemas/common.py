"""Common API response and structured error schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ApiErrorResponse(BaseModel):
    """Deterministic structured HTTP error payload."""

    error_code: str = Field(..., min_length=1, description="Machine-readable error code")
    message: str = Field(..., min_length=1, description="Human-readable explanation")
    details: dict[str, Any] = Field(default_factory=dict, description="Contextual error metadata")


class HealthResponse(BaseModel):
    """System readiness and offline environment summary."""

    status: Literal["ok"] = "ok"
    app_name: str
    version: str
    os_platform: str
    workspace_ready: bool
