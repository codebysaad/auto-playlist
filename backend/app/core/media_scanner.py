"""Mode-filtered local folder media scanner (Audio + Video-only or Image-only)."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import MediaAsset, Project
from app.schemas.project import VisualMode
from app.utils.ffmpeg_runner import (
    MediaCategory,
    ProbeMetadata,
    probe_media_file,
    resolve_ffprobe_binary,
)

AUDIO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus"}
)
VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".mov", ".mkv", ".webm", ".avi"}
)
IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp"}
)
OS_METADATA_FILENAMES: frozenset[str] = frozenset(
    {".ds_store", "thumbs.db", "desktop.ini"}
)


@dataclass(frozen=True, slots=True)
class ScannedFileCandidate:
    """In-memory probed and hashed media file ready for SQLite synchronization."""

    file_path: str
    file_name: str
    file_hash: str
    metadata: ProbeMetadata


@dataclass(frozen=True, slots=True)
class FolderScanSummary:
    """Raw filesystem scan and FFprobe outcome prior to DB persistence."""

    valid_files: list[ScannedFileCandidate]
    ignored_opposite_visual_count: int
    ignored_unsupported_count: int
    ignored_corrupt_count: int

    @property
    def ignored_files_count(self) -> int:
        return (
            self.ignored_opposite_visual_count
            + self.ignored_unsupported_count
            + self.ignored_corrupt_count
        )


def compute_sha256(file_path: Path) -> str:
    """Compute C-accelerated SHA-256 hex digest of a local file."""
    with file_path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def classify_extension(
    ext_lower: str,
    visual_mode: VisualMode,
) -> MediaCategory | Literal["opposite_visual", "unsupported"]:
    """Classify a lowercase file suffix according to the active visual_mode (F-02)."""
    if ext_lower in AUDIO_EXTENSIONS:
        return "audio"

    active_visual_exts = VIDEO_EXTENSIONS if visual_mode == "video" else IMAGE_EXTENSIONS
    opposite_visual_exts = IMAGE_EXTENSIONS if visual_mode == "video" else VIDEO_EXTENSIONS

    if ext_lower in active_visual_exts:
        return visual_mode
    if ext_lower in opposite_visual_exts:
        return "opposite_visual"
    return "unsupported"


def scan_directory_sync(
    source_dir: Path,
    visual_mode: VisualMode,
    ffprobe_bin: str | None = None,
) -> FolderScanSummary:
    """Synchronously classify, hash, and probe files in ``source_dir`` (run via to_thread)."""
    resolved_dir = source_dir.resolve()
    entries = sorted(
        (
            entry
            for entry in resolved_dir.iterdir()
            if entry.is_file()
            and not entry.name.startswith(".")
            and entry.name.lower() not in OS_METADATA_FILENAMES
        ),
        key=lambda p: p.name.lower(),
    )

    # Resolve ffprobe lazily only if at least one audio or video file needs probing.
    resolved_ffprobe: str | None = ffprobe_bin

    valid_files: list[ScannedFileCandidate] = []
    ignored_opposite = 0
    ignored_unsupported = 0
    ignored_corrupt = 0

    for entry in entries:
        category = classify_extension(entry.suffix.lower(), visual_mode)
        if category == "opposite_visual":
            ignored_opposite += 1
            continue
        if category == "unsupported":
            ignored_unsupported += 1
            continue

        if category in ("audio", "video") and resolved_ffprobe is None:
            resolved_ffprobe = resolve_ffprobe_binary()

        try:
            meta = probe_media_file(
                file_path=entry,
                expected_type=category,
                ffprobe_bin=resolved_ffprobe,
            )
            digest = compute_sha256(entry)
        except (ValueError, OSError):
            ignored_corrupt += 1
            continue

        valid_files.append(
            ScannedFileCandidate(
                file_path=str(entry.resolve()),
                file_name=entry.name,
                file_hash=digest,
                metadata=meta,
            )
        )

    return FolderScanSummary(
        valid_files=valid_files,
        ignored_opposite_visual_count=ignored_opposite,
        ignored_unsupported_count=ignored_unsupported,
        ignored_corrupt_count=ignored_corrupt,
    )


async def scan_and_sync_project_media(
    session: AsyncSession,
    project: Project,
) -> tuple[list[MediaAsset], list[MediaAsset], FolderScanSummary, datetime]:
    """Scan ``project.source_dir`` off-event-loop and reconcile ``media_assets`` in SQLite."""
    from app.main import AppError

    source_path = Path(project.source_dir)
    if not source_path.exists() or not source_path.is_dir():
        raise AppError(
            error_code="SOURCE_DIR_NOT_FOUND",
            message="Folder sumber project tidak ditemukan di disk.",
            status_code=400,
            details={"source_dir": project.source_dir},
        )

    mode: VisualMode = "image" if project.visual_mode == "image" else "video"
    summary = await asyncio.to_thread(scan_directory_sync, source_path, mode)
    now = datetime.now(UTC)

    # Load existing project assets so unchanged files keep their primary key IDs & LUFS cache.
    existing_stmt = select(MediaAsset).where(MediaAsset.project_id == project.id)
    existing_assets = list((await session.scalars(existing_stmt)).all())
    existing_by_path: dict[str, MediaAsset] = {a.file_path: a for a in existing_assets}

    # Lookup any known LUFS cache across the database matching the scanned SHA-256 hashes.
    audio_hashes = [c.file_hash for c in summary.valid_files if c.metadata.media_type == "audio"]
    known_lufs_by_hash: dict[str, str] = {}
    if audio_hashes:
        lufs_stmt = select(MediaAsset.file_hash, MediaAsset.lufs_json).where(
            MediaAsset.file_hash.in_(audio_hashes),
            MediaAsset.lufs_json.is_not(None),
        )
        for fhash, lufs_payload in (await session.execute(lufs_stmt)).all():
            if isinstance(lufs_payload, str) and lufs_payload:
                known_lufs_by_hash[str(fhash)] = lufs_payload

    seen_paths: set[str] = set()
    synced_assets: list[MediaAsset] = []

    for item in summary.valid_files:
        seen_paths.add(item.file_path)
        cached_lufs = (
            known_lufs_by_hash.get(item.file_hash)
            if item.metadata.media_type == "audio"
            else None
        )
        existing = existing_by_path.get(item.file_path)
        if existing is not None and existing.media_type == item.metadata.media_type:
            hash_changed = existing.file_hash != item.file_hash
            existing.file_name = item.file_name
            existing.file_hash = item.file_hash
            existing.duration_sec = item.metadata.duration_sec
            existing.width = item.metadata.width
            existing.height = item.metadata.height
            existing.fps = item.metadata.fps
            if hash_changed:
                existing.lufs_json = cached_lufs
            elif existing.lufs_json is None and cached_lufs is not None:
                existing.lufs_json = cached_lufs
            existing.scanned_at = now
            synced_assets.append(existing)
        else:
            if existing is not None:
                await session.delete(existing)
            new_asset = MediaAsset(
                project_id=project.id,
                media_type=item.metadata.media_type,
                file_path=item.file_path,
                file_name=item.file_name,
                file_hash=item.file_hash,
                duration_sec=item.metadata.duration_sec,
                width=item.metadata.width,
                height=item.metadata.height,
                fps=item.metadata.fps,
                lufs_json=cached_lufs,
                scanned_at=now,
            )
            session.add(new_asset)
            synced_assets.append(new_asset)

    # Remove stale rows (deleted files or opposite-mode leftovers).
    for old_path, old_asset in existing_by_path.items():
        if old_path not in seen_paths:
            await session.delete(old_asset)

    project.updated_at = now
    await session.commit()
    for asset in synced_assets:
        await session.refresh(asset)

    audio_list = sorted(
        (a for a in synced_assets if a.media_type == "audio"),
        key=lambda a: a.file_name.lower(),
    )
    visual_list = sorted(
        (a for a in synced_assets if a.media_type == mode),
        key=lambda a: a.file_name.lower(),
    )
    return audio_list, visual_list, summary, now
