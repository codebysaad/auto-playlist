"""Pydantic v2 DTO schemas for Render validation, parallel jobs, SSE events, and Preview."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.project import FallbackMode

RenderJobStatus = Literal[
    "queued",
    "preparing",
    "rendering",
    "completed",
    "failed",
    "cancelled",
    "interrupted",
]


class RenderValidateRequest(BaseModel):
    project_id: str
    variation_ids: list[str] = Field(..., min_length=1)


class RenderValidateIssue(BaseModel):
    variation_id: str
    variation_name: str
    error_code: str
    message: str
    audio_duration_sec: float
    visual_cycle_duration_sec: float
    shortfall_sec: float


class RenderValidateResponse(BaseModel):
    ok: bool
    error_code: str | None = None
    message: str
    issues: list[RenderValidateIssue] = Field(default_factory=list)


class RenderStartRequest(BaseModel):
    project_id: str
    variation_ids: list[str] = Field(..., min_length=1)
    max_parallel_renders: int = Field(default=2, ge=1, le=8)
    threads_per_worker: int = Field(default=2, ge=1, le=32)
    use_gpu: bool = True
    preferred_encoder: str | None = None
    force_continue: bool = False
    fallback_mode: FallbackMode | None = None


class RenderJobResponse(BaseModel):
    id: str
    project_id: str
    variation_id: str
    variation_name: str | None = None
    status: RenderJobStatus
    progress_pct: float
    current_fps: float | None = None
    eta_sec: float | None = None
    encoder_used: str | None = None
    force_fallback_mode: FallbackMode | None = None
    output_video_path: str | None = None
    output_txt_path: str | None = None
    output_json_path: str | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class PreviewRequest(BaseModel):
    variation_id: str
    start_sec: float = Field(default=0.0, ge=0.0)
    duration_sec: float = Field(default=6.0, ge=2.0, le=15.0)
    resolution: Literal["480p", "720p"] = "480p"
    stack_id: str | None = None


class PreviewResponse(BaseModel):
    clip_id: str
    url: str
    duration_sec: float
    width: int
    height: int
    encoder_used: str
