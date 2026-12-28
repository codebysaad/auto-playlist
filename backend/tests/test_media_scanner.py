"""Tests for Task T2.2 (FFprobe wrapper, progress parser, mode-filtered mixed MP4+JPG scanner)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import (
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    get_db_session,
    init_db,
)
from app.main import create_app
from app.utils.ffmpeg_runner import (
    FFmpegProgressParser,
    parse_frame_rate,
    resolve_ffmpeg_binary,
    run_media_subprocess,
)


def _generate_real_media_fixture_folder(folder: Path) -> None:
    """Create real audio (.wav, .mp3), video (.mp4), image (.jpg, .png), and junk files."""
    ffmpeg_bin = resolve_ffmpeg_binary()

    # 1. Real 2.0s 44.1kHz stereo WAV audio
    wav_path = folder / "01_lofi_intro.wav"
    rc1, _, err1 = run_media_subprocess(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100:duration=2.0",
            "-ac",
            "2",
            str(wav_path),
        ]
    )
    assert rc1 == 0, err1

    # 2. Real 3.5s MP3 audio
    mp3_path = folder / "02_chill_beat.mp3"
    rc2, _, err2 = run_media_subprocess(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=528:sample_rate=44100:duration=3.5",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            str(mp3_path),
        ]
    )
    assert rc2 == 0, err2

    # 3. Real 2.5s 640x360 @ 24fps MP4 video (with an audio track to verify video probing)
    mp4_path = folder / "loop_cafe.mp4"
    rc3, _, err3 = run_media_subprocess(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=640x360:rate=24:duration=2.5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:duration=2.5",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(mp4_path),
        ]
    )
    assert rc3 == 0, err3

    # 4. Real 1280x720 JPG & 800x600 PNG static images via vectorized NumPy + OpenCV
    jpg_img = np.full((720, 1280, 3), (40, 90, 180), dtype=np.uint8)
    ok_jpg, jpg_buf = cv2.imencode(".jpg", jpg_img)
    assert ok_jpg
    jpg_buf.tofile(str(folder / "sunset_cover.jpg"))

    png_img = np.full((600, 800, 3), (120, 60, 40), dtype=np.uint8)
    ok_png, png_buf = cv2.imencode(".png", png_img)
    assert ok_png
    png_buf.tofile(str(folder / "night_window.png"))

    # 5. Unsupported text file + corrupted 0-byte fake mp3 + OS metadata file
    (folder / "notes.txt").write_text("tracklist draft", encoding="utf-8")
    (folder / "broken_track.mp3").write_bytes(b"NOT_A_VALID_AUDIO_STREAM")
    (folder / "desktop.ini").write_text("[.ShellClassInfo]", encoding="utf-8")


def test_ffmpeg_progress_parser_and_frame_rate() -> None:
    assert parse_frame_rate("30000/1001") == pytest.approx(29.97, rel=1e-3)
    assert parse_frame_rate("24/1") == 24.0
    assert parse_frame_rate("0/0") is None
    assert parse_frame_rate(None) is None

    parser = FFmpegProgressParser(total_duration_sec=20.0)
    assert parser.feed_line("frame=150") is None
    assert parser.feed_line("fps=60.5") is None
    assert parser.feed_line("out_time_us=10000000") is None
    assert parser.feed_line("speed=2.0x") is None

    mid_snap = parser.feed_line("progress=continue")
    assert mid_snap is not None
    assert mid_snap.out_time_sec == 10.0
    assert mid_snap.progress_pct == 50.0
    assert mid_snap.current_fps == 60.5
    assert mid_snap.eta_sec == 5.0
    assert mid_snap.is_finished is False

    end_snap = parser.feed_line("progress=end")
    assert end_snap is not None
    assert end_snap.progress_pct == 100.0
    assert end_snap.eta_sec == 0.0
    assert end_snap.is_finished is True


async def test_mixed_folder_scan_filters_by_visual_mode_and_preserves_ids(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "scanner_test.db"
    test_engine = create_sqlite_async_engine(db_file)
    session_factory = create_session_factory(test_engine)
    await init_db(test_engine)

    mixed_dir = tmp_path / "mixed_media"
    mixed_dir.mkdir()
    _generate_real_media_fixture_folder(mixed_dir)

    test_app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    test_app.dependency_overrides[get_db_session] = override_get_db

    try:
        with TestClient(test_app) as client:
            # 1. Create project in VIDEO mode pointing to mixed MP4 + JPG/PNG + WAV/MP3 folder
            create_resp = client.post(
                "/api/v1/projects",
                json={
                    "name": "Mixed Folder Video Mode",
                    "source_dir": str(mixed_dir),
                    "visual_mode": "video",
                },
            )
            assert create_resp.status_code == 201
            project_id = create_resp.json()["id"]

            # 2. Scan in VIDEO mode: must pick 2 valid audios + 1 MP4 video, ignore 2 images + 1 txt + 1 corrupt mp3
            scan_video_resp = client.post(f"/api/v1/projects/{project_id}/scan")
            assert scan_video_resp.status_code == 200
            sv = scan_video_resp.json()

            assert sv["visual_mode"] == "video"
            assert sv["audio_count"] == 2
            assert sv["visual_count"] == 1
            assert sv["ignored_opposite_visual_count"] == 2  # sunset_cover.jpg + night_window.png
            assert sv["ignored_unsupported_count"] == 1  # notes.txt (desktop.ini skipped automatically)
            assert sv["ignored_corrupt_count"] == 1  # broken_track.mp3
            assert sv["ignored_files_count"] == 4

            # Verify accurate FFprobe duration, resolution, and FPS on MP4 & WAV
            mp4_asset = sv["visual_assets"][0]
            assert mp4_asset["file_name"] == "loop_cafe.mp4"
            assert mp4_asset["media_type"] == "video"
            assert mp4_asset["width"] == 640
            assert mp4_asset["height"] == 360
            assert mp4_asset["fps"] == pytest.approx(24.0, abs=0.1)
            assert mp4_asset["duration_sec"] == pytest.approx(2.5, abs=0.15)

            wav_asset = sv["audio_assets"][0]
            assert wav_asset["file_name"] == "01_lofi_intro.wav"
            assert wav_asset["duration_sec"] == pytest.approx(2.0, abs=0.1)
            first_audio_ids = [a["id"] for a in sv["audio_assets"]]

            # 3. Re-scanning unchanged folder preserves existing audio MediaAsset UUIDs!
            rescan_resp = client.post(f"/api/v1/projects/{project_id}/scan")
            assert rescan_resp.status_code == 200
            assert [a["id"] for a in rescan_resp.json()["audio_assets"]] == first_audio_ids

            # 4. Switch project to IMAGE mode and scan again: must pick 2 images, ignore 1 MP4!
            patch_resp = client.patch(
                f"/api/v1/projects/{project_id}",
                json={"visual_mode": "image"},
            )
            assert patch_resp.status_code == 200

            scan_img_resp = client.post(f"/api/v1/projects/{project_id}/scan")
            assert scan_img_resp.status_code == 200
            si = scan_img_resp.json()

            assert si["visual_mode"] == "image"
            assert si["audio_count"] == 2
            assert si["visual_count"] == 2
            assert si["ignored_opposite_visual_count"] == 1  # loop_cafe.mp4 ignored in image mode!
            assert si["ignored_unsupported_count"] == 1  # notes.txt
            assert si["ignored_corrupt_count"] == 1  # broken_track.mp3
            assert si["ignored_files_count"] == 3

            # Audio IDs remain stable across visual_mode switches!
            assert [a["id"] for a in si["audio_assets"]] == first_audio_ids

            by_name = {v["file_name"]: v for v in si["visual_assets"]}
            assert by_name["sunset_cover.jpg"]["width"] == 1280
            assert by_name["sunset_cover.jpg"]["height"] == 720
            assert by_name["sunset_cover.jpg"]["duration_sec"] is None
            assert by_name["night_window.png"]["width"] == 800
            assert by_name["night_window.png"]["height"] == 600
    finally:
        await dispose_db(test_engine)
