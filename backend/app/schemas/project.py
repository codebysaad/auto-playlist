"""Pydantic v2 DTO schemas for Project CRUD and audio/visual configurations."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

VisualMode = Literal["video", "image"]
AspectRatioMode = Literal["fill_crop", "fit_blur", "fit_black"]
FallbackMode = Literal["black_screen", "freeze_frame"]
VideoStrategy = Literal["single_loop", "mix_all", "hybrid"]
ImageDurationMode = Literal["fixed_seconds", "even_split"]
OutputFps = Literal[24, 30, 60]


class AudioConfig(BaseModel):
    """Project-level audio mastering and crossfade parameters."""

    crossfade_sec: float = Field(default=3.0, ge=0.0, le=15.0)
    target_lufs: float = Field(default=-14.0, ge=-30.0, le=-5.0)
    true_peak_dbtp: float = Field(default=-1.0, ge=-6.0, le=0.0)


class VisualConfig(BaseModel):
    """Project-level output resolution, aspect ratio, looping, and video/image timeline rules."""

    output_width: int = Field(default=1920, ge=256, le=7680)
    output_height: int = Field(default=1080, ge=256, le=4320)
    fps: OutputFps = 30
    aspect_ratio_mode: AspectRatioMode = "fill_crop"
    loop_visual: bool = True
    fallback_mode: FallbackMode = "black_screen"

    # Video-mode settings (F-08)
    video_strategy: VideoStrategy = "single_loop"
    selected_video_id: str | None = None
    hybrid_video_ids: list[str] = Field(default_factory=list)
    shuffle_videos: bool = False

    # Image-mode settings (F-10, F-11)
    image_duration_mode: ImageDurationMode = "even_split"
    fixed_image_seconds: float = Field(default=8.0, ge=0.5, le=600.0)
    image_crossfade_sec: float = Field(default=1.0, ge=0.0, le=10.0)
    ken_burns_enabled: bool = True

    @field_validator("output_width", "output_height")
    @classmethod
    def validate_even_dimension(cls, value: int) -> int:
        if value % 2 != 0:
            raise ValueError("Dimensi resolusi output wajib bilangan genap untuk kompatibilitas H.264 (yuv420p).")
        return value


class MediaAssetResponse(BaseModel):
    """Serialized scanned media asset belonging to a project."""

    id: str
    project_id: str
    media_type: Literal["audio", "video", "image"]
    file_path: str
    file_name: str
    file_hash: str
    duration_sec: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    has_lufs_cache: bool = False
    scanned_at: datetime


class ProjectCreateRequest(BaseModel):
    """Payload to create a new persistent project."""

    name: str = Field(..., min_length=1, max_length=255)
    source_dir: str = Field(..., min_length=1)
    output_dir: str | None = Field(default=None)
    visual_mode: VisualMode = "video"
    audio_config: AudioConfig = Field(default_factory=AudioConfig)
    visual_config: VisualConfig = Field(default_factory=VisualConfig)
    active_stack_id: str | None = None

    @field_validator("name")
    @classmethod
    def strip_and_validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Nama project tidak boleh kosong.")
        return cleaned


class ProjectUpdateRequest(BaseModel):
    """Partial update payload for an existing project."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    source_dir: str | None = Field(default=None, min_length=1)
    output_dir: str | None = Field(default=None)
    visual_mode: VisualMode | None = None
    audio_config: AudioConfig | None = None
    visual_config: VisualConfig | None = None
    active_stack_id: str | None = None

    @field_validator("name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Nama project tidak boleh kosong.")
        return cleaned


class ProjectResponse(BaseModel):
    """Summary representation of a project with media & variation counters."""

    id: str
    name: str
    source_dir: str
    output_dir: str
    visual_mode: VisualMode
    audio_config: AudioConfig
    visual_config: VisualConfig
    active_stack_id: str | None = None
    audio_count: int = 0
    visual_count: int = 0
    variation_count: int = 0
    created_at: datetime
    updated_at: datetime


class ProjectDetailResponse(ProjectResponse):
    """Full project detail including currently scanned media assets."""

    media_assets: list[MediaAssetResponse] = Field(default_factory=list)


class ProjectDeleteResponse(BaseModel):
    """Confirmation payload after deleting a project and cascading its records."""

    id: str
    deleted: bool = True


class ProjectScanResponse(BaseModel):
    """Mode-filtered folder scan result including valid assets and ignored file breakdown."""

    project_id: str
    visual_mode: VisualMode
    source_dir: str
    audio_assets: list[MediaAssetResponse] = Field(default_factory=list)
    visual_assets: list[MediaAssetResponse] = Field(default_factory=list)
    audio_count: int = 0
    visual_count: int = 0
    ignored_files_count: int = 0
    ignored_opposite_visual_count: int = 0
    ignored_unsupported_count: int = 0
    ignored_corrupt_count: int = 0
    scanned_at: datetime
