"""System health, hardware capability probing, and native folder picker endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Body, Query

from app.config import settings
from app.core.hardware import probe_system_hardware_async
from app.schemas.common import HealthResponse
from app.schemas.system import (
    FolderPickRequest,
    FolderPickResponse,
    HardwareProbeResponse,
)
from app.utils.folder_picker import pick_folder_subprocess

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def get_system_health() -> HealthResponse:
    """Verify backend availability and local workspace readiness."""
    workspace_ready = (
        settings.workspace_dir.is_dir()
        and settings.temp_dir.is_dir()
        and settings.outputs_dir.is_dir()
    )
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        os_platform=settings.os_platform,
        workspace_ready=workspace_ready,
    )


@router.get("/hardware", response_model=HardwareProbeResponse)
async def get_system_hardware(
    refresh: bool = Query(default=False, description="Force re-running 1-frame encoder probes"),
) -> HardwareProbeResponse:
    """Detect FFmpeg, logical CPU cores, and GPU/CPU H.264 encoders passing a 1-frame test."""
    return await probe_system_hardware_async(force_refresh=refresh)


@router.post("/pick-folder", response_model=FolderPickResponse)
async def post_pick_folder(
    payload: FolderPickRequest | None = Body(default=None),
) -> FolderPickResponse:
    """Launch an isolated tkinter.filedialog subprocess and return the selected folder path."""
    req = payload if payload is not None else FolderPickRequest()
    result = await pick_folder_subprocess(
        title=req.title,
        initial_dir=req.initial_dir,
    )
    raw_path = result.get("path")
    return FolderPickResponse(
        path=str(raw_path) if isinstance(raw_path, str) and raw_path else None,
        cancelled=bool(result.get("cancelled", False)),
    )
