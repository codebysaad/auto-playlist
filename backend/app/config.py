"""Centralized cross-platform path and application configuration."""

from __future__ import annotations

import platform
from dataclasses import dataclass
from pathlib import Path


def escape_ffmpeg_path(path: Path) -> str:
    """Escape a filesystem path for safe embedding inside FFmpeg filtergraphs.

    Converts backslashes to forward slashes and escapes colons (e.g. Windows
    drive letters like ``C:`` -> ``C\\:``) and single quotes as required by
    FFmpeg filter option parsing.
    """
    posix_str = path.resolve().as_posix()
    escaped = posix_str.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    return escaped


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Immutable runtime settings derived from the monorepo root."""

    app_name: str
    app_version: str
    os_platform: str
    root_dir: Path
    backend_dir: Path
    plugins_dir: Path
    frontend_dist_dir: Path
    workspace_dir: Path
    db_path: Path
    overlays_dir: Path
    lufs_cache_dir: Path
    temp_dir: Path
    outputs_dir: Path

    def ensure_workspace_dirs(self) -> None:
        """Create required local runtime directories if they do not exist."""
        for directory in (
            self.workspace_dir,
            self.overlays_dir,
            self.lufs_cache_dir,
            self.temp_dir,
            self.outputs_dir,
            self.plugins_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


def build_settings(root_override: Path | None = None) -> AppSettings:
    """Construct application settings anchored to the monorepo root directory."""
    backend_dir = Path(__file__).resolve().parent.parent
    root_dir = root_override.resolve() if root_override is not None else backend_dir.parent
    workspace_dir = root_dir / "workspace"

    return AppSettings(
        app_name="Playlist Gen's",
        app_version="0.1.0",
        os_platform=platform.system(),
        root_dir=root_dir,
        backend_dir=backend_dir,
        plugins_dir=root_dir / "plugins",
        frontend_dist_dir=root_dir / "frontend" / "dist",
        workspace_dir=workspace_dir,
        db_path=workspace_dir / "playlist_gens.db",
        overlays_dir=workspace_dir / "assets" / "overlays",
        lufs_cache_dir=workspace_dir / "cache" / "lufs",
        temp_dir=workspace_dir / "temp",
        outputs_dir=workspace_dir / "outputs",
    )


settings = build_settings()
