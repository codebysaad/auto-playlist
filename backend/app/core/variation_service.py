"""Persistence service bridging the playlist generator with SQLite (per-project uniqueness)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.playlist_gen import (
    TrackCandidate,
    compute_permutation_capacity,
    generate_playlist_variations,
)
from app.db.models import MediaAsset, PlaylistVariation, Project
from app.schemas.playlist import (
    GenerationSamplingMode,
    VariationDeleteResponse,
    VariationGenerateRequest,
    VariationGenerateResponse,
    VariationResponse,
    VariationTrackItem,
    VariationVisualUpdateRequest,
)
from app.schemas.project import AudioConfig, VisualConfig


async def get_project_or_404(session: AsyncSession, project_id: str) -> Project:
    """Load a project or raise a structured PROJECT_NOT_FOUND error."""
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


def parse_track_ids(raw_json: str) -> list[str]:
    """Decode a stored ``track_ids_json`` column into a list of asset IDs."""
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [str(item) for item in data]


def _project_crossfade_sec(project: Project) -> float:
    try:
        return AudioConfig.model_validate_json(project.audio_config_json).crossfade_sec
    except ValueError:
        return AudioConfig().crossfade_sec


async def _load_audio_assets(session: AsyncSession, project_id: str) -> list[MediaAsset]:
    stmt = select(MediaAsset).where(
        MediaAsset.project_id == project_id,
        MediaAsset.media_type == "audio",
    )
    assets = list((await session.scalars(stmt)).all())
    return sorted(assets, key=lambda a: (a.file_name.lower(), a.id))


def build_variation_response(
    variation: PlaylistVariation,
    assets_by_id: dict[str, MediaAsset],
) -> VariationResponse:
    """Serialize a variation with its resolved (or missing) tracklist."""
    track_items: list[VariationTrackItem] = []
    for position, asset_id in enumerate(parse_track_ids(variation.track_ids_json), start=1):
        asset = assets_by_id.get(asset_id)
        track_items.append(
            VariationTrackItem(
                position=position,
                asset_id=asset_id,
                file_name=asset.file_name if asset is not None else None,
                duration_sec=asset.duration_sec if asset is not None else None,
                is_missing=asset is None,
            )
        )
    parsed_visual_cfg: VisualConfig | None = None
    if variation.visual_config_json:
        try:
            parsed_visual_cfg = VisualConfig.model_validate_json(variation.visual_config_json)
        except ValueError:
            parsed_visual_cfg = None

    return VariationResponse(
        id=variation.id,
        project_id=variation.project_id,
        variation_index=variation.variation_index,
        name=variation.name,
        songs_count=len(track_items),
        sequence_hash=variation.sequence_hash,
        estimated_duration_sec=variation.estimated_duration_sec,
        has_missing_tracks=any(t.is_missing for t in track_items),
        visual_source_dir=variation.visual_source_dir,
        visual_config=parsed_visual_cfg,
        tracks=track_items,
        created_at=variation.created_at,
    )


async def list_project_variations(
    session: AsyncSession,
    project: Project,
) -> list[VariationResponse]:
    """Return all stored variations of a project ordered by variation_index."""
    stmt = (
        select(PlaylistVariation)
        .where(PlaylistVariation.project_id == project.id)
        .order_by(PlaylistVariation.variation_index.asc())
    )
    variations = list((await session.scalars(stmt)).all())
    assets_by_id = {a.id: a for a in await _load_audio_assets(session, project.id)}
    return [build_variation_response(v, assets_by_id) for v in variations]


async def generate_and_persist_variations(
    session: AsyncSession,
    project: Project,
    request: VariationGenerateRequest,
) -> VariationGenerateResponse:
    """Generate a unique batch off-event-loop and persist it atomically in one transaction."""
    from app.main import AppError

    audio_assets = await _load_audio_assets(session, project.id)
    # Canonical key = file name relative to the project source folder (ALGORITHMS.md §1.2).
    assets_by_key = {a.file_name: a for a in audio_assets}
    assets_by_id = {a.id: a for a in audio_assets}
    candidates = [
        TrackCandidate(id=a.file_name, duration_sec=float(a.duration_sec or 0.0))
        for a in audio_assets
    ]

    existing_stmt = select(PlaylistVariation).where(PlaylistVariation.project_id == project.id)
    existing = list((await session.scalars(existing_stmt)).all())
    existing_hashes = {v.sequence_hash for v in existing}

    k = request.songs_per_playlist
    space_count = 0
    for variation in existing:
        ids = parse_track_ids(variation.track_ids_json)
        if len(ids) == k and all(i in assets_by_id for i in ids):
            space_count += 1

    generated = await asyncio.to_thread(
        partial(
            generate_playlist_variations,
            tracks=candidates,
            songs_per_playlist=k,
            variation_count=request.variation_count,
            existing_hashes=frozenset(existing_hashes),
            existing_space_count=space_count,
            crossfade_sec=_project_crossfade_sec(project),
            seed=request.seed,
        )
    )

    now = datetime.now(UTC)
    next_index = max((v.variation_index for v in existing), default=0)
    new_rows: list[PlaylistVariation] = []
    for item in generated:
        next_index += 1
        new_rows.append(
            PlaylistVariation(
                project_id=project.id,
                variation_index=next_index,
                name=f"Variasi #{next_index:03d}",
                track_ids_json=json.dumps([assets_by_key[key].id for key in item.track_ids]),
                sequence_hash=item.sequence_hash,
                estimated_duration_sec=item.estimated_duration_sec,
                created_at=now,
            )
        )

    session.add_all(new_rows)
    project.updated_at = now
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            error_code="VARIATION_HASH_CONFLICT",
            message="Terjadi konflik urutan duplikat saat menyimpan. Silakan generate ulang.",
            status_code=409,
        ) from exc

    modes = {item.sampling_mode for item in generated}
    sampling_mode: GenerationSamplingMode = (
        "mixed" if len(modes) > 1 else ("dense" if "dense" in modes else "sparse")
    )
    total_capacity = compute_permutation_capacity(len(candidates), k)

    return VariationGenerateResponse(
        project_id=project.id,
        songs_per_playlist=k,
        requested_count=request.variation_count,
        generated_count=len(new_rows),
        sampling_mode=sampling_mode,
        total_capacity=total_capacity,
        existing_count_before=space_count,
        remaining_capacity_after=max(0, total_capacity - space_count - len(new_rows)),
        variations=[build_variation_response(row, assets_by_id) for row in new_rows],
    )


async def delete_project_variations(
    session: AsyncSession,
    project: Project,
    variation_id: str | None = None,
) -> VariationDeleteResponse:
    """Delete one variation (by ID) or every variation of a project."""
    from app.main import AppError

    if variation_id is not None:
        variation = await session.get(PlaylistVariation, variation_id)
        if variation is None or variation.project_id != project.id:
            raise AppError(
                error_code="VARIATION_NOT_FOUND",
                message="Variasi playlist tidak ditemukan pada project ini.",
                status_code=404,
                details={"variation_id": variation_id},
            )
        await session.delete(variation)
        deleted_ids = [variation_id]
    else:
        ids_stmt = select(PlaylistVariation.id).where(PlaylistVariation.project_id == project.id)
        deleted_ids = [str(i) for i in (await session.scalars(ids_stmt)).all()]
        await session.execute(
            delete(PlaylistVariation).where(PlaylistVariation.project_id == project.id)
        )

    project.updated_at = datetime.now(UTC)
    await session.commit()
    return VariationDeleteResponse(
        project_id=project.id,
        deleted_ids=deleted_ids,
        deleted_count=len(deleted_ids),
    )


async def update_variation_visual(
    session: AsyncSession,
    project: Project,
    variation_id: str,
    payload: VariationVisualUpdateRequest,
) -> VariationResponse:
    """Set or reset a per-playlist visual folder and VisualConfig override."""
    from app.main import AppError

    variation = await session.get(PlaylistVariation, variation_id)
    if variation is None or variation.project_id != project.id:
        raise AppError(
            error_code="VARIATION_NOT_FOUND",
            message="Variasi playlist tidak ditemukan pada project ini.",
            status_code=404,
            details={"variation_id": variation_id},
        )

    if "visual_source_dir" in payload.model_fields_set:
        if payload.visual_source_dir is None or not payload.visual_source_dir.strip():
            variation.visual_source_dir = None
        else:
            candidate = Path(payload.visual_source_dir.strip()).expanduser().resolve()
            if not candidate.exists() or not candidate.is_dir():
                raise AppError(
                    error_code="VISUAL_DIR_NOT_FOUND",
                    message="Folder visual playlist tidak ditemukan atau bukan direktori.",
                    status_code=400,
                    details={"visual_source_dir": str(candidate)},
                )
            variation.visual_source_dir = str(candidate)

    if "visual_config" in payload.model_fields_set:
        variation.visual_config_json = (
            payload.visual_config.model_dump_json()
            if payload.visual_config is not None
            else None
        )

    project.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(variation)
    assets_by_id = {a.id: a for a in await _load_audio_assets(session, project.id)}
    return build_variation_response(variation, assets_by_id)
