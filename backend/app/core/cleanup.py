"""Automatic temp-directory cleanup and startup hygiene helpers."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)


def cleanup_temp_files(
    temp_dir: Path | None = None,
    max_age_seconds: float = 3600.0,
    include_previews: bool = True,
) -> int:
    """Delete stale temporary WAV files and old preview clips from ``workspace/temp``."""
    target_dir = (temp_dir if temp_dir is not None else settings.temp_dir).resolve()
    if not target_dir.is_dir():
        return 0

    now = time.time()
    removed = 0

    for entry in target_dir.iterdir():
        if not entry.is_file():
            continue
        if entry.name.startswith("master_") and entry.suffix.lower() == ".wav":
            try:
                if (now - entry.stat().st_mtime) >= max_age_seconds:
                    entry.unlink()
                    removed += 1
            except OSError as exc:
                logger.debug("Could not remove temp file '%s': %s", entry.name, exc)

    if include_previews:
        previews_dir = target_dir / "previews"
        if previews_dir.is_dir():
            for clip in previews_dir.iterdir():
                if not clip.is_file():
                    continue
                try:
                    if (now - clip.stat().st_mtime) >= max_age_seconds:
                        clip.unlink()
                        removed += 1
                except OSError as exc:
                    logger.debug("Could not remove preview file '%s': %s", clip.name, exc)

    return removed
