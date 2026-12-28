"""Tests for Task T4.1 & T4.2 (Two-pass LUFS cache, crossfade clamping, WAV build & exports)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.audio_engine import (
    AudioTrackInput,
    build_master_audio_wav,
    build_tracklist_exports,
    compute_tracklist_timestamps,
    format_chapter_timestamp,
    get_or_analyze_lufs_cached,
    write_tracklist_files,
)
from app.db.models import MediaAsset, Project
from app.db.session import (
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    init_db,
)
from app.utils.ffmpeg_runner import (
    probe_media_file,
    resolve_ffmpeg_binary,
    run_media_subprocess,
)


def _make_sine_wav(path: Path, freq: int, duration_sec: float, volume: float = 0.25) -> None:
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
            f"sine=frequency={freq}:sample_rate=44100:duration={duration_sec}",
            "-af",
            f"volume={volume}",
            "-ac",
            "2",
            str(path),
        ]
    )
    assert rc == 0, err


def test_timestamp_and_chapter_formatters() -> None:
    tracks = [
        AudioTrackInput("1", Path("a.wav"), "01_Morning.wav", "h1", 100.0),
        AudioTrackInput("2", Path("b.wav"), "02_Coffee.wav", "h2", 4.0),
        AudioTrackInput("3", Path("c.wav"), "03_Rain.wav", "h3", 120.0),
    ]
    # Requested 5s crossfade:
    # - between 100s and 4s -> clamped to 4/2 - 0.1 = 1.9s
    # - between 4s and 120s -> clamped to 4/2 - 0.1 = 1.9s
    entries, crossfades, total = compute_tracklist_timestamps(tracks, requested_crossfade_sec=5.0)
    assert crossfades == pytest.approx([1.9, 1.9], abs=1e-3)
    assert entries[0].start_sec == 0.0
    assert entries[1].start_sec == pytest.approx(98.1, abs=1e-3)
    assert entries[2].start_sec == pytest.approx(100.2, abs=1e-3)
    assert total == pytest.approx(220.2, abs=1e-3)

    assert format_chapter_timestamp(65.0, use_hours=False) == "01:05"
    assert format_chapter_timestamp(3665.0, use_hours=True) == "01:01:05"

    txt, payload = build_tracklist_exports(
        variation_name="Variasi #001",
        sequence_hash="abc",
        entries=entries,
        total_duration_sec=total,
        target_lufs=-14.0,
        crossfade_sec=5.0,
    )
    assert "00:00 - 01_Morning" in txt
    assert "01:38 - 02_Coffee" in txt
    assert payload["total_duration_sec"] == pytest.approx(220.2, abs=1e-2)
    assert len(payload["tracks"]) == 3


async def test_lufs_cache_and_two_pass_crossfade_master_wav(tmp_path: Path) -> None:
    wav1 = tmp_path / "song_one.wav"
    wav2 = tmp_path / "song_two.wav"
    _make_sine_wav(wav1, 440, 3.0, volume=0.15)
    _make_sine_wav(wav2, 528, 3.0, volume=0.55)

    engine = create_sqlite_async_engine(tmp_path / "lufs_test.db")
    factory = create_session_factory(engine)
    await init_db(engine)

    try:
        async with factory() as session:
            proj = Project(
                name="LUFS Test",
                source_dir=str(tmp_path),
                output_dir=str(tmp_path),
                visual_mode="video",
            )
            session.add(proj)
            await session.flush()

            a1 = MediaAsset(
                project_id=proj.id,
                media_type="audio",
                file_path=str(wav1),
                file_name=wav1.name,
                file_hash="hash_song_1",
                duration_sec=3.0,
            )
            a2 = MediaAsset(
                project_id=proj.id,
                media_type="audio",
                file_path=str(wav2),
                file_name=wav2.name,
                file_hash="hash_song_2",
                duration_sec=3.0,
            )
            session.add_all([a1, a2])
            await session.commit()

            m1_first, hit1_first = await get_or_analyze_lufs_cached(session, a1, target_lufs=-14.0)
            m1_second, hit1_second = await get_or_analyze_lufs_cached(session, a1, target_lufs=-14.0)
            m2, hit2 = await get_or_analyze_lufs_cached(session, a2, target_lufs=-14.0)

            assert hit1_first is False
            assert hit1_second is True
            assert hit2 is False
            assert m1_first.input_i == m1_second.input_i

        master_wav = tmp_path / "out" / "master_audio.wav"
        result = build_master_audio_wav(
            tracks=[
                AudioTrackInput("1", wav1, wav1.name, "hash_song_1", 3.0, lufs=m1_first),
                AudioTrackInput("2", wav2, wav2.name, "hash_song_2", 3.0, lufs=m2),
            ],
            output_wav_path=master_wav,
            variation_name="Variasi #001",
            sequence_hash="seq123",
            target_lufs=-14.0,
            true_peak_dbtp=-1.0,
            crossfade_sec=1.0,
        )

        assert master_wav.is_file()
        probed = probe_media_file(master_wav, expected_type="audio")
        # 3.0 + 3.0 - 1.0 crossfade = 5.0s
        assert probed.duration_sec == pytest.approx(5.0, abs=0.25)

        txt_path, json_path = write_tracklist_files(
            result,
            tmp_path / "out" / "tracklist.txt",
            tmp_path / "out" / "tracklist.json",
        )
        assert txt_path.is_file()
        assert json_path.is_file()
        parsed_json = json.loads(json_path.read_text(encoding="utf-8"))
        assert parsed_json["variation_name"] == "Variasi #001"
        assert parsed_json["tracks"][1]["start_sec"] == pytest.approx(2.0, abs=1e-2)
    finally:
        await dispose_db(engine)
