"""Integration tests for Task T5.3, T7.1, and T7.2 (Render validate, preview clip, fallback)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.compositor import CompiledEffectLayer, FrameCompositor
from app.core.render_pipeline import render_plan_with_audio
from app.core.visual_planner import VisualAssetInput, build_visual_plan
from app.effects.builtins.motion_effects import DjBassBounceEffect
from app.schemas.project import VisualConfig
from app.utils.ffmpeg_runner import probe_media_file, resolve_ffmpeg_binary, run_media_subprocess


def _create_mini_wav(path: Path, dur_sec: float = 2.0) -> None:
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
            f"sine=frequency=220:sample_rate=44100:duration={dur_sec}",
            "-ac",
            "2",
            str(path),
        ]
    )
    assert rc == 0, err


def _create_mini_image(path: Path) -> None:
    import cv2
    import numpy as np

    img = np.full((360, 640, 3), (60, 120, 180), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    buf.tofile(str(path))


def test_render_plan_with_audio_and_effects_stack(tmp_path: Path) -> None:
    wav_path = tmp_path / "mini_master.wav"
    img_path = tmp_path / "bg.jpg"
    out_mp4 = tmp_path / "out.mp4"
    _create_mini_wav(wav_path, dur_sec=2.0)
    _create_mini_image(img_path)

    cfg = VisualConfig(
        output_width=640,
        output_height=360,
        fps=24,
        aspect_ratio_mode="fill_crop",
        image_duration_mode="even_split",
        ken_burns_enabled=True,
    )
    plan = build_visual_plan(
        visual_mode="image",
        assets=[
            VisualAssetInput("i1", "image", img_path, img_path.name, None, 640, 360, None)
        ],
        config=cfg,
        target_duration_sec=2.0,
    )
    comp = FrameCompositor(
        [CompiledEffectLayer(effect_id="dj_bass_bounce", effect=DjBassBounceEffect())]
    )
    enc = render_plan_with_audio(
        plan=plan,
        master_audio_path=wav_path,
        output_mp4_path=out_mp4,
        encoder="libx264",
        threads=2,
        compositor=comp,
    )
    assert enc == "libx264"
    assert out_mp4.is_file()
    probed = probe_media_file(out_mp4, expected_type="video")
    assert probed.width == 640
    assert probed.height == 360
    assert probed.duration_sec == pytest.approx(2.0, abs=0.4)
