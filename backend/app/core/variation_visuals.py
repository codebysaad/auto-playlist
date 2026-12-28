"""Single source of truth for resolving per-playlist visual folder and VisualConfig overrides."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

from app.core.media_scanner import (
    IMAGE_EXTENSIONS,
    OS_METADATA_FILENAMES,
    VIDEO_EXTENSIONS,
)
from app.core.visual_planner import VisualAssetInput
from app.db.models import MediaAsset, PlaylistVariation, Project
from app.schemas.project import VisualConfig, VisualMode
from app.utils.ffmpeg_runner import probe_media_file, resolve_ffprobe_binary


def parse_variation_visual_config(raw_json: str | None) -> VisualConfig | None:
    """Decode optional ``PlaylistVariation.visual_config_json`` override safely."""
    if not raw_json:
        return None
    try:
        return VisualConfig.model_validate_json(raw_json)
    except ValueError:
        return None


def _scan_visual_folder_sync(folder: Path, visual_mode: VisualMode) -> list[VisualAssetInput]:
    """Scan a playlist-specific folder strictly for visual files matching ``visual_mode``."""
    allowed_exts = VIDEO_EXTENSIONS if visual_mode == "video" else IMAGE_EXTENSIONS
    entries = sorted(
        (
            entry
            for entry in folder.resolve().iterdir()
            if entry.is_file()
            and not entry.name.startswith(".")
            and entry.name.lower() not in OS_METADATA_FILENAMES
            and entry.suffix.lower() in allowed_exts
        ),
        key=lambda p: p.name.lower(),
    )
    if not entries:
        return []

    ffprobe_bin: str | None = resolve_ffprobe_binary() if visual_mode == "video" else None
    results: list[VisualAssetInput] = []
    for entry in entries:
        try:
            meta = probe_media_file(
                file_path=entry,
                expected_type=visual_mode,
                ffprobe_bin=ffprobe_bin,
            )
        except (ValueError, OSError):
            continue
        results.append(
            VisualAssetInput(
                id=str(entry.resolve()),
                media_type=visual_mode,
                file_path=entry.resolve(),
                file_name=entry.name,
                duration_sec=meta.duration_sec,
                width=meta.width,
                height=meta.height,
                fps=meta.fps,
            )
        )
    return results


async def resolve_variation_visuals(
    project: Project,
    variation: PlaylistVariation,
    project_assets: Sequence[MediaAsset],
) -> tuple[VisualConfig, list[VisualAssetInput], VisualMode]:
    """Resolve effective ``VisualConfig`` and visual assets for a specific variation.

    If ``variation.visual_config_json`` is set, it overrides the project's default config.
    If ``variation.visual_source_dir`` is set, visual assets are scanned in alphabetical order
    directly from that folder; otherwise the project's scanned visual assets are used.
    """
    visual_mode: VisualMode = "image" if project.visual_mode == "image" else "video"
    override_cfg = parse_variation_visual_config(variation.visual_config_json)
    effective_cfg = (
        override_cfg
        if override_cfg is not None
        else VisualConfig.model_validate_json(project.visual_config_json)
    )

    if variation.visual_source_dir:
        custom_dir = Path(variation.visual_source_dir)
        if custom_dir.is_dir():
            custom_assets = await asyncio.to_thread(
                _scan_visual_folder_sync, custom_dir, visual_mode
            )
            return effective_cfg, custom_assets, visual_mode
        return effective_cfg, [], visual_mode

    fallback_assets = [
        VisualAssetInput(
            id=a.id,
            media_type="image" if a.media_type == "image" else "video",
            file_path=Path(a.file_path),
            file_name=a.file_name,
            duration_sec=a.duration_sec,
            width=a.width,
            height=a.height,
            fps=a.fps,
        )
        for a in project_assets
        if a.media_type == visual_mode
    ]
    return effective_cfg, fallback_assets, visual_mode
