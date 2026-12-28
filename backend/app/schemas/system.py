"""Pydantic v2 DTO schemas for system hardware probe and native folder picker."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EncoderProbeItem(BaseModel):
    """Result of a 1-frame real FFmpeg encode test for a candidate H.264 encoder."""

    name: str = Field(..., description="FFmpeg video encoder identifier")
    is_gpu: bool = Field(..., description="True when backed by GPU hardware acceleration")
    available: bool = Field(..., description="True if 1-frame null-muxer probe succeeded")
    detail: str | None = Field(default=None, description="Status or concise failure message")


class HardwareProbeResponse(BaseModel):
    """System CPU/GPU capabilities and FFmpeg/FFprobe availability summary."""

    os_platform: str
    cpu_cores: int = Field(..., ge=1)
    recommended_parallel_renders: int = Field(..., ge=1)
    recommended_threads_per_worker: int = Field(..., ge=1)
    ffmpeg_available: bool
    ffprobe_available: bool
    ffmpeg_path: str | None = None
    ffprobe_path: str | None = None
    ffmpeg_version: str | None = None
    encoders: list[EncoderProbeItem] = Field(default_factory=list)
    available_encoders: list[str] = Field(default_factory=list)
    preferred_encoder: str | None = None
    gpu_acceleration_available: bool


class FolderPickRequest(BaseModel):
    """Optional configuration for the native OS folder selection dialog."""

    title: str = Field(
        default="Pilih Folder",
        min_length=1,
        max_length=120,
        description="Dialog window title",
    )
    initial_dir: str | None = Field(
        default=None,
        description="Optional starting directory path",
    )


class FolderPickResponse(BaseModel):
    """Selected local directory path or cancellation indicator."""

    path: str | None = Field(
        default=None,
        description="Resolved absolute directory path, or null if user cancelled",
    )
    cancelled: bool = Field(..., description="True when the dialog was closed without selection")
