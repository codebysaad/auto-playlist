"""CRUD REST API endpoints for persistent workspace projects."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.media_scanner import scan_and_sync_project_media
from app.db.models import EffectStack, MediaAsset, PlaylistVariation, Project
from app.db.session import get_db_session
from app.schemas.project import (
    AudioConfig,
    MediaAssetResponse,
    ProjectCreateRequest,
    ProjectDeleteResponse,
    ProjectDetailResponse,
    ProjectResponse,
    ProjectScanResponse,
    ProjectUpdateRequest,
    VisualConfig,
    VisualMode,
)

router = APIRouter(prefix="/projects", tags=["projects"])


def _validate_source_dir(raw_path: str) -> str:
    """Resolve and verify that the source folder exists on the local filesystem."""
    from app.main import AppError

    cleaned = raw_path.strip()
    if not cleaned:
        raise AppError(
            error_code="INVALID_SOURCE_DIR",
            message="Path folder sumber tidak boleh kosong.",
            status_code=400,
        )
    try:
        candidate = Path(cleaned).expanduser().resolve()
    except OSError as exc:
        raise AppError(
            error_code="INVALID_SOURCE_DIR",
            message=f"Format path folder sumber tidak valid: {exc}",
            status_code=400,
            details={"source_dir": raw_path},
        ) from exc

    if not candidate.exists() or not candidate.is_dir():
        raise AppError(
            error_code="SOURCE_DIR_NOT_FOUND",
            message="Folder sumber tidak ditemukan atau bukan direktori yang valid.",
            status_code=400,
            details={"source_dir": str(candidate)},
        )
    return str(candidate)


def _resolve_output_dir(raw_path: str | None) -> str:
    """Resolve output directory path or fall back to workspace/outputs."""
    from app.main import AppError

    if raw_path is None or not raw_path.strip():
        settings.outputs_dir.mkdir(parents=True, exist_ok=True)
        return str(settings.outputs_dir.resolve())

    try:
        candidate = Path(raw_path.strip()).expanduser().resolve()
    except OSError as exc:
        raise AppError(
            error_code="INVALID_OUTPUT_DIR",
            message=f"Format path folder output tidak valid: {exc}",
            status_code=400,
            details={"output_dir": raw_path},
        ) from exc

    if candidate.exists() and not candidate.is_dir():
        raise AppError(
            error_code="INVALID_OUTPUT_DIR",
            message="Path output menunjuk ke sebuah file, bukan direktori.",
            status_code=400,
            details={"output_dir": str(candidate)},
        )
    return str(candidate)


async def _ensure_stack_exists_if_set(
    session: AsyncSession,
    stack_id: str | None,
) -> None:
    """Verify referenced EffectStack exists before binding active_stack_id."""
    from app.main import AppError

    if stack_id is None:
        return
    stack = await session.get(EffectStack, stack_id)
    if stack is None:
        raise AppError(
            error_code="EFFECT_STACK_NOT_FOUND",
            message="Effect stack yang dipilih tidak ditemukan di database.",
            status_code=404,
            details={"active_stack_id": stack_id},
        )


def _parse_audio_config(raw_json: str) -> AudioConfig:
    try:
        data = json.loads(raw_json)
        if isinstance(data, dict):
            return AudioConfig.model_validate(data)
    except Exception:
        pass
    return AudioConfig()


def _parse_visual_config(raw_json: str) -> VisualConfig:
    try:
        data = json.loads(raw_json)
        if isinstance(data, dict):
            return VisualConfig.model_validate(data)
    except Exception:
        pass
    return VisualConfig()


def _serialize_asset(asset: MediaAsset) -> MediaAssetResponse:
    if asset.media_type == "video":
        media_type: Literal["audio", "video", "image"] = "video"
    elif asset.media_type == "image":
        media_type = "image"
    else:
        media_type = "audio"

    return MediaAssetResponse(
        id=asset.id,
        project_id=asset.project_id,
        media_type=media_type,
        file_path=asset.file_path,
        file_name=asset.file_name,
        file_hash=asset.file_hash,
        duration_sec=asset.duration_sec,
        width=asset.width,
        height=asset.height,
        fps=asset.fps,
        has_lufs_cache=bool(asset.lufs_json),
        scanned_at=asset.scanned_at,
    )


async def _get_project_or_404(session: AsyncSession, project_id: str) -> Project:
    from app.main import AppError

    project = await session.get(Project, project_id)
    if project is None:
        raise AppError(
            error_code="PROJECT_NOT_FOUND",
            message="Project tidak ditemukan.",
            status_code=404,
            details={"project_id": project_id},
        )
    return project


async def _fetch_project_counts(
    session: AsyncSession,
    project_ids: list[str],
) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    """Batch-aggregate audio_count, visual_count, and variation_count per project."""
    if not project_ids:
        return {}, {}, {}

    media_stmt = (
        select(MediaAsset.project_id, MediaAsset.media_type, func.count(MediaAsset.id))
        .where(MediaAsset.project_id.in_(project_ids))
        .group_by(MediaAsset.project_id, MediaAsset.media_type)
    )
    media_rows = (await session.execute(media_stmt)).all()

    audio_counts: dict[str, int] = {}
    visual_counts: dict[str, int] = {}
    for pid, mtype, cnt in media_rows:
        if mtype == "audio":
            audio_counts[pid] = int(cnt)
        else:
            visual_counts[pid] = visual_counts.get(pid, 0) + int(cnt)

    var_stmt = (
        select(PlaylistVariation.project_id, func.count(PlaylistVariation.id))
        .where(PlaylistVariation.project_id.in_(project_ids))
        .group_by(PlaylistVariation.project_id)
    )
    var_rows = (await session.execute(var_stmt)).all()
    var_counts = {str(pid): int(cnt) for pid, cnt in var_rows}

    return audio_counts, visual_counts, var_counts


def _build_project_response(
    project: Project,
    audio_count: int = 0,
    visual_count: int = 0,
    variation_count: int = 0,
) -> ProjectResponse:
    mode: VisualMode = "image" if project.visual_mode == "image" else "video"
    return ProjectResponse(
        id=project.id,
        name=project.name,
        source_dir=project.source_dir,
        output_dir=project.output_dir,
        visual_mode=mode,
        audio_config=_parse_audio_config(project.audio_config_json),
        visual_config=_parse_visual_config(project.visual_config_json),
        active_stack_id=project.active_stack_id,
        audio_count=audio_count,
        visual_count=visual_count,
        variation_count=variation_count,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.get("", response_model=list[ProjectResponse])
async def list_projects(
    session: AsyncSession = Depends(get_db_session),
) -> list[ProjectResponse]:
    """Return all saved projects ordered by most recently updated."""
    stmt = select(Project).order_by(Project.updated_at.desc(), Project.created_at.desc())
    projects = list((await session.scalars(stmt)).all())
    pids = [p.id for p in projects]
    audio_map, visual_map, var_map = await _fetch_project_counts(session, pids)

    return [
        _build_project_response(
            project=p,
            audio_count=audio_map.get(p.id, 0),
            visual_count=visual_map.get(p.id, 0),
            variation_count=var_map.get(p.id, 0),
        )
        for p in projects
    ]


@router.post("", response_model=ProjectDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ProjectDetailResponse:
    """Create and persist a new project in SQLite."""
    resolved_source = _validate_source_dir(payload.source_dir)
    resolved_output = _resolve_output_dir(payload.output_dir)
    await _ensure_stack_exists_if_set(session, payload.active_stack_id)

    project = Project(
        name=payload.name,
        source_dir=resolved_source,
        output_dir=resolved_output,
        visual_mode=payload.visual_mode,
        audio_config_json=payload.audio_config.model_dump_json(),
        visual_config_json=payload.visual_config.model_dump_json(),
        active_stack_id=payload.active_stack_id,
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)

    summary = _build_project_response(project)
    return ProjectDetailResponse(**summary.model_dump(), media_assets=[])


@router.get("/{project_id}", response_model=ProjectDetailResponse)
async def get_project_detail(
    project_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> ProjectDetailResponse:
    """Fetch full project configuration and its currently scanned media assets."""
    project = await _get_project_or_404(session, project_id)
    assets_stmt = (
        select(MediaAsset)
        .where(MediaAsset.project_id == project.id)
        .order_by(MediaAsset.media_type.asc(), MediaAsset.file_name.asc())
    )
    assets = list((await session.scalars(assets_stmt)).all())
    _, _, var_map = await _fetch_project_counts(session, [project.id])

    audio_cnt = sum(1 for a in assets if a.media_type == "audio")
    visual_cnt = sum(1 for a in assets if a.media_type == project.visual_mode)
    summary = _build_project_response(
        project=project,
        audio_count=audio_cnt,
        visual_count=visual_cnt,
        variation_count=var_map.get(project.id, 0),
    )
    return ProjectDetailResponse(
        **summary.model_dump(),
        media_assets=[_serialize_asset(a) for a in assets],
    )


@router.patch("/{project_id}", response_model=ProjectDetailResponse)
async def update_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ProjectDetailResponse:
    """Partially update project metadata, visual mode, or audio/visual configurations."""
    project = await _get_project_or_404(session, project_id)
    fields_set = payload.model_fields_set

    if "name" in fields_set and payload.name is not None:
        project.name = payload.name

    if "source_dir" in fields_set and payload.source_dir is not None:
        project.source_dir = _validate_source_dir(payload.source_dir)

    if "output_dir" in fields_set:
        project.output_dir = _resolve_output_dir(payload.output_dir)

    if "active_stack_id" in fields_set:
        await _ensure_stack_exists_if_set(session, payload.active_stack_id)
        project.active_stack_id = payload.active_stack_id

    if "audio_config" in fields_set and payload.audio_config is not None:
        project.audio_config_json = payload.audio_config.model_dump_json()

    if "visual_config" in fields_set and payload.visual_config is not None:
        project.visual_config_json = payload.visual_config.model_dump_json()

    if (
        "visual_mode" in fields_set
        and payload.visual_mode is not None
        and payload.visual_mode != project.visual_mode
    ):
        # F-02: Mixed video + image assets in one project are strictly prohibited.
        old_mode = project.visual_mode
        project.visual_mode = payload.visual_mode
        await session.execute(
            delete(MediaAsset).where(
                MediaAsset.project_id == project.id,
                MediaAsset.media_type == old_mode,
            )
        )

    project.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(project)

    return await get_project_detail(project_id=project.id, session=session)


@router.delete("/{project_id}", response_model=ProjectDeleteResponse)
async def delete_project(
    project_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> ProjectDeleteResponse:
    """Delete a project and cascade-remove its scanned assets, variations, and render jobs."""
    project = await _get_project_or_404(session, project_id)
    await session.delete(project)
    await session.commit()
    return ProjectDeleteResponse(id=project_id, deleted=True)


@router.post("/{project_id}/scan", response_model=ProjectScanResponse)
async def scan_project_folder(
    project_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> ProjectScanResponse:
    """Scan project's source_dir filtered by active visual_mode and persist metadata."""
    project = await _get_project_or_404(session, project_id)
    audio_assets, visual_assets, summary, scanned_at = await scan_and_sync_project_media(
        session=session,
        project=project,
    )
    mode: VisualMode = "image" if project.visual_mode == "image" else "video"
    return ProjectScanResponse(
        project_id=project.id,
        visual_mode=mode,
        source_dir=project.source_dir,
        audio_assets=[_serialize_asset(a) for a in audio_assets],
        visual_assets=[_serialize_asset(v) for v in visual_assets],
        audio_count=len(audio_assets),
        visual_count=len(visual_assets),
        ignored_files_count=summary.ignored_files_count,
        ignored_opposite_visual_count=summary.ignored_opposite_visual_count,
        ignored_unsupported_count=summary.ignored_unsupported_count,
        ignored_corrupt_count=summary.ignored_corrupt_count,
        scanned_at=scanned_at,
    )
