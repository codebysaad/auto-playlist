"""Unit tests for Task T5.1, T5.2, and T5.3 (Video/Image Visual Planner & Looping Validator)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.visual_planner import (
    VisualAssetInput,
    build_aspect_ratio_filter,
    build_visual_plan,
    smoothstep,
)
from app.schemas.project import VisualConfig


def _vid(vid_id: str, duration: float) -> VisualAssetInput:
    return VisualAssetInput(
        id=vid_id,
        media_type="video",
        file_path=Path(f"{vid_id}.mp4"),
        file_name=f"{vid_id}.mp4",
        duration_sec=duration,
        width=1920,
        height=1080,
        fps=30.0,
    )


def _img(img_id: str) -> VisualAssetInput:
    return VisualAssetInput(
        id=img_id,
        media_type="image",
        file_path=Path(f"{img_id}.jpg"),
        file_name=f"{img_id}.jpg",
        duration_sec=None,
        width=1280,
        height=720,
        fps=None,
    )


def test_aspect_ratio_filters_and_smoothstep() -> None:
    assert "crop=1920:1080" in build_aspect_ratio_filter(1920, 1080, "fill_crop")
    assert "pad=1920:1080" in build_aspect_ratio_filter(1920, 1080, "fit_black")
    assert "gblur=sigma=25" in build_aspect_ratio_filter(1920, 1080, "fit_blur")

    assert smoothstep(-1.0) == 0.0
    assert smoothstep(0.0) == 0.0
    assert smoothstep(0.5) == pytest.approx(0.5)
    assert smoothstep(1.0) == 1.0
    assert smoothstep(2.0) == 1.0


def test_video_strategies_looping_on_and_off_fallback() -> None:
    videos = [_vid("v1", 4.0), _vid("v2", 6.0), _vid("v3", 5.0)]

    # single_loop with looping ON covering 10s -> 4 + 4 + 2 = 10
    cfg_single = VisualConfig(video_strategy="single_loop", selected_video_id="v1", loop_visual=True)
    plan_single = build_visual_plan("video", videos, cfg_single, target_duration_sec=10.0)
    assert plan_single.needs_fallback is False
    assert sum(s.duration_sec for s in plan_single.segments) == pytest.approx(10.0)
    assert all(s.source_path is not None and s.source_path.name == "v1.mp4" for s in plan_single.segments)

    # hybrid subset with looping OFF shorter than audio -> triggers fallback flag
    cfg_hybrid = VisualConfig(
        video_strategy="hybrid",
        hybrid_video_ids=["v1", "v3"],
        loop_visual=False,
        fallback_mode="black_screen",
    )
    plan_short = build_visual_plan(
        "video", videos, cfg_hybrid, target_duration_sec=15.0, force_continue=False
    )
    assert plan_short.cycle_duration_sec == pytest.approx(9.0)
    assert plan_short.needs_fallback is True
    assert plan_short.shortfall_sec == pytest.approx(6.0)

    # force_continue with freeze_frame appends exact 6s tail
    plan_forced = build_visual_plan(
        "video",
        videos,
        cfg_hybrid,
        target_duration_sec=15.0,
        force_continue=True,
        fallback_mode_override="freeze_frame",
    )
    assert plan_forced.segments[-1].kind == "freeze_frame"
    assert plan_forced.segments[-1].duration_sec == pytest.approx(6.0)
    assert sum(s.duration_sec for s in plan_forced.segments) == pytest.approx(15.0)


def test_image_even_split_and_fixed_seconds_fallback() -> None:
    images = [_img("i1"), _img("i2"), _img("i3")]

    cfg_even = VisualConfig(
        image_duration_mode="even_split",
        image_crossfade_sec=1.0,
        ken_burns_enabled=True,
    )
    plan_even = build_visual_plan("image", images, cfg_even, target_duration_sec=20.0)
    assert plan_even.needs_fallback is False
    assert len(plan_even.segments) == 3
    assert plan_even.segments[0].ken_burns_zoom_in is True
    assert plan_even.segments[1].ken_burns_zoom_in is False

    # fixed_seconds: 3 * 4.0 - 2 * 1.0 = 10.0s cycle vs 16.0s target -> 6.0s shortfall
    cfg_fixed = VisualConfig(
        image_duration_mode="fixed_seconds",
        fixed_image_seconds=4.0,
        image_crossfade_sec=1.0,
        loop_visual=False,
        fallback_mode="black_screen",
    )
    plan_fixed = build_visual_plan(
        "image", images, cfg_fixed, target_duration_sec=16.0, force_continue=True
    )
    assert plan_fixed.cycle_duration_sec == pytest.approx(10.0)
    assert plan_fixed.needs_fallback is True
    assert plan_fixed.shortfall_sec == pytest.approx(6.0)
    assert plan_fixed.segments[-1].kind == "black_screen"
    assert plan_fixed.segments[-1].duration_sec == pytest.approx(6.0)
