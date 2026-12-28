"""Tests for per-playlist visual folder & VisualConfig overrides inside a single project."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.variation_visuals import resolve_variation_visuals
from app.db.models import MediaAsset, PlaylistVariation, Project
from app.db.session import (
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    get_db_session,
    init_db,
)
from app.main import create_app
from app.utils.ffmpeg_runner import resolve_ffmpeg_binary, run_media_subprocess


def _make_mini_mp4(path: Path, dur_sec: float = 1.0) -> None:
    ffmpeg_bin = resolve_ffmpeg_binary()
    rc, _, err = run_media_subprocess(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size=320x240:rate=24:duration={dur_sec}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ]
    )
    assert rc == 0, err


async def test_per_playlist_visual_override_api_and_resolver(tmp_path: Path) -> None:
    engine = create_sqlite_async_engine(tmp_path / "per_playlist_visual.db")
    factory = create_session_factory(engine)
    await init_db(engine)

    src_root = tmp_path / "project_root"
    pl1_vid_dir = tmp_path / "videos_pl01"
    pl2_vid_dir = tmp_path / "videos_pl02"
    src_root.mkdir()
    pl1_vid_dir.mkdir()
    pl2_vid_dir.mkdir()

    _make_mini_mp4(pl1_vid_dir / "02_second.mp4", 1.0)
    _make_mini_mp4(pl1_vid_dir / "01_first.mp4", 1.0)
    _make_mini_mp4(pl2_vid_dir / "01_other.mp4", 2.0)

    app = create_app()

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db

    try:
        async with factory() as session:
            proj = Project(
                name="Multi-Playlist Project",
                source_dir=str(src_root),
                output_dir=str(tmp_path / "out"),
                visual_mode="video",
            )
            session.add(proj)
            await session.flush()

            a1 = MediaAsset(
                project_id=proj.id,
                media_type="audio",
                file_path=str(src_root / "001.mp3"),
                file_name="001.mp3",
                file_hash="a" * 64,
                duration_sec=60.0,
            )
            v1 = PlaylistVariation(
                project_id=proj.id,
                variation_index=1,
                name="PL01 - Small-Town Kindness",
                track_ids_json=f'["{a1.id}"]',
                sequence_hash="hash_pl01",
                estimated_duration_sec=60.0,
            )
            v2 = PlaylistVariation(
                project_id=proj.id,
                variation_index=2,
                name="PL02 - Family Keepsakes",
                track_ids_json=f'["{a1.id}"]',
                sequence_hash="hash_pl02",
                estimated_duration_sec=60.0,
            )
            session.add_all([a1, v1, v2])
            await session.commit()
            pid, v1_id, v2_id = proj.id, v1.id, v2.id

        with TestClient(app) as client:
            patch1 = client.patch(
                f"/api/v1/projects/{pid}/variations/{v1_id}/visual",
                json={
                    "visual_source_dir": str(pl1_vid_dir),
                    "visual_config": {
                        "output_width": 1920,
                        "output_height": 1080,
                        "fps": 30,
                        "aspect_ratio_mode": "fill_crop",
                        "loop_visual": True,
                        "fallback_mode": "black_screen",
                        "video_strategy": "mix_all",
                        "shuffle_videos": False,
                    },
                },
            )
            assert patch1.status_code == 200, patch1.text
            assert patch1.json()["visual_source_dir"] == str(pl1_vid_dir.resolve())
            assert patch1.json()["visual_config"]["video_strategy"] == "mix_all"
            assert patch1.json()["visual_config"]["shuffle_videos"] is False

            patch2 = client.patch(
                f"/api/v1/projects/{pid}/variations/{v2_id}/visual",
                json={"visual_source_dir": str(pl2_vid_dir)},
            )
            assert patch2.status_code == 200

            bad_dir = client.patch(
                f"/api/v1/projects/{pid}/variations/{v1_id}/visual",
                json={"visual_source_dir": str(tmp_path / "missing_folder")},
            )
            assert bad_dir.status_code == 400
            assert bad_dir.json()["error_code"] == "VISUAL_DIR_NOT_FOUND"

        async with factory() as session:
            proj_db = await session.get(Project, pid)
            v1_db = await session.get(PlaylistVariation, v1_id)
            v2_db = await session.get(PlaylistVariation, v2_id)
            assert proj_db is not None and v1_db is not None and v2_db is not None

            cfg1, vis1, mode1 = await resolve_variation_visuals(proj_db, v1_db, [])
            cfg2, vis2, _ = await resolve_variation_visuals(proj_db, v2_db, [])

            assert mode1 == "video"
            assert cfg1.video_strategy == "mix_all"
            assert [v.file_name for v in vis1] == ["01_first.mp4", "02_second.mp4"]
            assert [v.file_name for v in vis2] == ["01_other.mp4"]
            assert cfg2.video_strategy == "single_loop"  # inherits project default
    finally:
        await dispose_db(engine)
