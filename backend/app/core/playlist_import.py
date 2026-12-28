"""Import curated themed playlists from JSON by mapping ``brief`` (.md) -> .mp3 audio files."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.playlist_gen import compute_sequence_hash, estimate_playlist_duration
from app.core.variation_service import (
    _load_audio_assets,
    _project_crossfade_sec,
    build_variation_response,
)
from app.db.models import MediaAsset, PlaylistVariation, Project
from app.schemas.playlist import ImportedPlaylistMissingTrack, VariationImportResponse

_LEADING_NUM_RE = re.compile(r"^(\d+)(?:\D|$)")


def extract_leading_sequence_number(value: str) -> int | None:
    """Extract a positive leading integer (e.g. ``'001-foo.md'`` -> ``1``)."""
    name = Path(value.strip()).name
    if not name:
        return None
    match = _LEADING_NUM_RE.match(name)
    if match is None:
        return None
    num = int(match.group(1))
    return num if num >= 0 else None


def map_brief_to_mp3_name(raw_ref: str) -> str:
    """Map a playlist track reference (e.g. ``001-song.md``) to its matching ``.mp3`` file name."""
    name = Path(raw_ref.strip()).name
    if not name:
        return ""
    suffix = Path(name).suffix.lower()
    if suffix == ".md":
        return f"{Path(name).stem}.mp3"
    if not suffix:
        return f"{name}.mp3"
    return name


def _format_playlist_name(entry: dict[str, Any], fallback_index: int) -> str:
    pl_id = str(entry.get("id") or "").strip()
    pl_title = str(entry.get("title") or "").strip()
    if pl_id and pl_title:
        return f"{pl_id} - {pl_title}"[:255]
    if pl_title:
        return pl_title[:255]
    if pl_id:
        return pl_id[:255]
    return f"Imported #{fallback_index:03d}"


def _extract_playlist_entries(payload: Any) -> list[dict[str, Any]]:
    from app.main import AppError

    if isinstance(payload, dict) and isinstance(payload.get("playlists"), list):
        return [item for item in payload["playlists"] if isinstance(item, dict)]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    raise AppError(
        error_code="INVALID_PLAYLIST_JSON",
        message="Format JSON playlist tidak valid. Harus memiliki array 'playlists'.",
        status_code=400,
    )


async def import_playlists_from_json(
    session: AsyncSession,
    project: Project,
    raw_bytes: bytes,
) -> VariationImportResponse:
    """Parse curated playlist JSON, match ``.md`` briefs to scanned ``.mp3`` files, and persist."""
    from app.main import AppError

    try:
        decoded = json.loads(raw_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AppError(
            error_code="INVALID_PLAYLIST_JSON",
            message=f"File JSON tidak dapat dibaca: {exc}",
            status_code=400,
        ) from exc

    playlist_entries = _extract_playlist_entries(decoded)
    if not playlist_entries:
        raise AppError(
            error_code="INVALID_PLAYLIST_JSON",
            message="File JSON tidak berisi daftar playlist.",
            status_code=400,
        )

    audio_assets = await _load_audio_assets(session, project.id)
    if not audio_assets:
        raise AppError(
            error_code="NO_AUDIO_TRACKS_AVAILABLE",
            message="Project belum memiliki file audio hasil scan. Jalankan Scan Folder terlebih dahulu.",
            status_code=400,
        )

    assets_by_id = {a.id: a for a in audio_assets}
    # Tier 1: exact filename, Tier 2: stem (any audio ext), Tier 3: leading sequence number.
    by_lower_name: dict[str, MediaAsset] = {a.file_name.lower(): a for a in audio_assets}
    by_lower_stem: dict[str, MediaAsset] = {
        Path(a.file_name).stem.lower(): a for a in audio_assets
    }
    by_seq_num: dict[int, MediaAsset] = {}
    for asset in audio_assets:
        seq_num = extract_leading_sequence_number(Path(asset.file_name).stem)
        if seq_num is not None and seq_num not in by_seq_num:
            by_seq_num[seq_num] = asset

    existing_stmt = select(PlaylistVariation).where(PlaylistVariation.project_id == project.id)
    existing = list((await session.scalars(existing_stmt)).all())
    seen_hashes: set[str] = {v.sequence_hash for v in existing}
    next_index = max((v.variation_index for v in existing), default=0)

    crossfade_sec = _project_crossfade_sec(project)
    now = datetime.now(UTC)

    new_rows: list[PlaylistVariation] = []
    missing_tracks: list[ImportedPlaylistMissingTrack] = []
    skipped_duplicate_count = 0
    skipped_empty_count = 0

    for idx, entry in enumerate(playlist_entries, start=1):
        pl_name = _format_playlist_name(entry, idx)
        raw_tracks = entry.get("tracks")
        if not isinstance(raw_tracks, list) or not raw_tracks:
            skipped_empty_count += 1
            continue

        matched_assets: list[MediaAsset] = []
        seen_in_playlist: set[str] = set()

        for track in raw_tracks:
            if not isinstance(track, dict):
                continue
            raw_ref = str(track.get("brief") or track.get("file_name") or "").strip()
            raw_id = str(track.get("id") or "").strip()
            expected_name = map_brief_to_mp3_name(raw_ref)
            if not expected_name and not raw_id:
                continue

            asset: MediaAsset | None = None
            if expected_name:
                asset = by_lower_name.get(expected_name.lower())
                if asset is None:
                    asset = by_lower_stem.get(Path(expected_name).stem.lower())
            if asset is None:
                seq_num = extract_leading_sequence_number(raw_id)
                if seq_num is None and raw_ref:
                    seq_num = extract_leading_sequence_number(raw_ref)
                if seq_num is not None:
                    asset = by_seq_num.get(seq_num)

            if asset is None:
                missing_tracks.append(
                    ImportedPlaylistMissingTrack(
                        playlist_name=pl_name,
                        brief=raw_ref or raw_id,
                        expected_file_name=expected_name or f"{raw_id}.mp3",
                        title=str(track.get("title")).strip() if track.get("title") else None,
                    )
                )
                continue

            if asset.id in seen_in_playlist:
                continue
            seen_in_playlist.add(asset.id)
            matched_assets.append(asset)

        if not matched_assets:
            skipped_empty_count += 1
            continue

        seq_hash = compute_sequence_hash([a.file_name for a in matched_assets])
        if seq_hash in seen_hashes:
            skipped_duplicate_count += 1
            continue

        seen_hashes.add(seq_hash)
        next_index += 1
        est_duration = estimate_playlist_duration(
            [float(a.duration_sec or 0.0) for a in matched_assets],
            crossfade_sec=crossfade_sec,
        )
        new_rows.append(
            PlaylistVariation(
                project_id=project.id,
                variation_index=next_index,
                name=pl_name,
                track_ids_json=json.dumps([a.id for a in matched_assets]),
                sequence_hash=seq_hash,
                estimated_duration_sec=est_duration,
                created_at=now,
            )
        )

    if new_rows:
        session.add_all(new_rows)
        project.updated_at = now
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise AppError(
                error_code="VARIATION_HASH_CONFLICT",
                message="Terjadi konflik urutan duplikat saat menyimpan playlist import.",
                status_code=409,
            ) from exc

    return VariationImportResponse(
        project_id=project.id,
        imported_count=len(new_rows),
        skipped_duplicate_count=skipped_duplicate_count,
        skipped_empty_count=skipped_empty_count,
        missing_tracks=missing_tracks,
        variations=[build_variation_response(row, assets_by_id) for row in new_rows],
    )
