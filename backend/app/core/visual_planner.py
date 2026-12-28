"""Deterministic visual timeline planner for Video & Image modes (ALGORITHMS.md Section 3)."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.schemas.project import AspectRatioMode, FallbackMode, VisualConfig, VisualMode


@dataclass(frozen=True, slots=True)
class VisualAssetInput:
    """Immutable descriptor of a scanned video or static image asset."""

    id: str
    media_type: Literal["video", "image"]
    file_path: Path
    file_name: str
    duration_sec: float | None
    width: int | None
    height: int | None
    fps: float | None


@dataclass(frozen=True, slots=True)
class TimelineSegment:
    """One scheduled visual segment inside a planned timeline."""

    kind: Literal["video", "image", "black_screen", "freeze_frame"]
    source_path: Path | None
    start_sec: float
    duration_sec: float
    trim_start_sec: float = 0.0
    crossfade_out_sec: float = 0.0
    ken_burns_zoom_in: bool = True


@dataclass(frozen=True, slots=True)
class VisualPlan:
    """Complete pre-render visual timeline covering ``target_duration_sec``."""

    visual_mode: VisualMode
    output_width: int
    output_height: int
    fps: int
    aspect_ratio_mode: AspectRatioMode
    target_duration_sec: float
    cycle_duration_sec: float
    loop_visual: bool
    needs_fallback: bool
    fallback_mode: FallbackMode | None
    shortfall_sec: float
    segments: list[TimelineSegment]


def smoothstep(t: float) -> float:
    """Smooth cubic Hermite interpolation s(t) = 3t^2 - 2t^3 clamped to [0, 1]."""
    x = min(1.0, max(0.0, t))
    return (3.0 * x * x) - (2.0 * x * x * x)


def build_aspect_ratio_filter(
    width: int,
    height: int,
    mode: AspectRatioMode,
    input_label: str = "0:v",
    output_label: str = "vnorm",
) -> str:
    """Build FFmpeg filtergraph segment enforcing locked WxH output aspect ratio."""
    if mode == "fill_crop":
        return (
            f"[{input_label}]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1[{output_label}]"
        )
    if mode == "fit_black":
        return (
            f"[{input_label}]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[{output_label}]"
        )
    # fit_blur
    return (
        f"[{input_label}]split=2[_bg][_fg];"
        f"[_bg]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},gblur=sigma=25[_bgb];"
        f"[_fg]scale={width}:{height}:force_original_aspect_ratio=decrease[_fgs];"
        f"[_bgb][_fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[{output_label}]"
    )


def select_video_cycle(
    assets: Sequence[VisualAssetInput],
    config: VisualConfig,
    seed: int | None = None,
) -> list[VisualAssetInput]:
    """Select and order the single-cycle video sequence for single_loop, mix_all, or hybrid."""
    videos = [a for a in assets if a.media_type == "video" and (a.duration_sec or 0.0) > 0.0]
    if not videos:
        raise ValueError("Tidak ada aset video valid untuk mode video.")

    by_id = {v.id: v for v in videos}
    if config.video_strategy == "single_loop":
        if config.selected_video_id and config.selected_video_id in by_id:
            return [by_id[config.selected_video_id]]
        return [videos[0]]

    if config.video_strategy == "hybrid":
        chosen = [by_id[vid] for vid in config.hybrid_video_ids if vid in by_id]
        if not chosen:
            chosen = list(videos)
    else:
        chosen = list(videos)

    if config.shuffle_videos and len(chosen) > 1:
        rng = random.Random(seed)
        rng.shuffle(chosen)

    return chosen


def plan_video_timeline(
    assets: Sequence[VisualAssetInput],
    config: VisualConfig,
    target_duration_sec: float,
    seed: int | None = None,
    force_continue: bool = False,
    fallback_mode_override: FallbackMode | None = None,
) -> VisualPlan:
    """Plan deterministic video segments (audio always muted) covering target_duration_sec."""
    cycle = select_video_cycle(assets, config, seed=seed)
    cycle_duration = round(sum(float(v.duration_sec or 0.0) for v in cycle), 4)
    target = max(0.0, float(target_duration_sec))
    shortfall = round(max(0.0, target - cycle_duration), 4)
    active_fallback = fallback_mode_override or config.fallback_mode
    needs_fallback = (not config.loop_visual) and shortfall > 0.01

    segments: list[TimelineSegment] = []
    cursor = 0.0

    if config.loop_visual:
        idx = 0
        while cursor < target - 1e-4:
            vid = cycle[idx % len(cycle)]
            dur = min(float(vid.duration_sec or 0.0), target - cursor)
            if dur <= 1e-4:
                break
            segments.append(
                TimelineSegment(
                    kind="video",
                    source_path=vid.file_path.resolve(),
                    start_sec=round(cursor, 4),
                    duration_sec=round(dur, 4),
                )
            )
            cursor += dur
            idx += 1
    else:
        for vid in cycle:
            if cursor >= target - 1e-4:
                break
            dur = min(float(vid.duration_sec or 0.0), target - cursor)
            if dur <= 1e-4:
                break
            segments.append(
                TimelineSegment(
                    kind="video",
                    source_path=vid.file_path.resolve(),
                    start_sec=round(cursor, 4),
                    duration_sec=round(dur, 4),
                )
            )
            cursor += dur

        if needs_fallback and force_continue:
            last_src = segments[-1].source_path if segments else cycle[-1].file_path.resolve()
            tail_dur = round(max(0.0, target - cursor), 4)
            if tail_dur > 1e-4:
                segments.append(
                    TimelineSegment(
                        kind=active_fallback,
                        source_path=last_src if active_fallback == "freeze_frame" else None,
                        start_sec=round(cursor, 4),
                        duration_sec=tail_dur,
                    )
                )

    return VisualPlan(
        visual_mode="video",
        output_width=config.output_width,
        output_height=config.output_height,
        fps=config.fps,
        aspect_ratio_mode=config.aspect_ratio_mode,
        target_duration_sec=round(target, 4),
        cycle_duration_sec=cycle_duration,
        loop_visual=config.loop_visual,
        needs_fallback=needs_fallback,
        fallback_mode=active_fallback if needs_fallback else None,
        shortfall_sec=shortfall if not config.loop_visual else 0.0,
        segments=segments,
    )


def plan_image_timeline(
    assets: Sequence[VisualAssetInput],
    config: VisualConfig,
    target_duration_sec: float,
    force_continue: bool = False,
    fallback_mode_override: FallbackMode | None = None,
) -> VisualPlan:
    """Plan static image slideshow with even_split/fixed_seconds, crossfade, and Ken Burns."""
    images = [a for a in assets if a.media_type == "image"]
    if not images:
        raise ValueError("Tidak ada aset gambar valid untuk mode gambar.")

    target = max(0.0, float(target_duration_sec))
    g = len(images)
    raw_cf = max(0.0, float(config.image_crossfade_sec)) if g > 1 else 0.0

    if config.image_duration_mode == "even_split":
        slide_dur = (target + (g - 1) * raw_cf) / g if g > 0 else target
        cf = min(raw_cf, max(0.0, (slide_dur / 2.0) - 0.05)) if g > 1 else 0.0
        # Recompute after clamping crossfade so total equals target exactly.
        if g > 1:
            slide_dur = (target + (g - 1) * cf) / g
        cycle_duration = round(target, 4)
    else:
        slide_dur = max(0.5, float(config.fixed_image_seconds))
        cf = min(raw_cf, max(0.0, (slide_dur / 2.0) - 0.05)) if g > 1 else 0.0
        cycle_duration = round(max(0.0, g * slide_dur - (g - 1) * cf), 4)

    shortfall = round(max(0.0, target - cycle_duration), 4)
    active_fallback = fallback_mode_override or config.fallback_mode
    needs_fallback = (
        config.image_duration_mode == "fixed_seconds"
        and (not config.loop_visual)
        and shortfall > 0.01
    )

    segments: list[TimelineSegment] = []
    cursor = 0.0
    step_idx = 0

    if config.image_duration_mode == "even_split" or config.loop_visual:
        while cursor < target - 1e-4:
            img = images[step_idx % g]
            is_last_even = config.image_duration_mode == "even_split" and step_idx == g - 1
            remaining = target - cursor
            dur = remaining if is_last_even else min(slide_dur, remaining + cf)
            if dur <= 1e-4:
                break
            cf_out = cf if (cursor + dur < target - 1e-4 and g > 1) else 0.0
            segments.append(
                TimelineSegment(
                    kind="image",
                    source_path=img.file_path.resolve(),
                    start_sec=round(cursor, 4),
                    duration_sec=round(dur, 4),
                    crossfade_out_sec=round(cf_out, 4),
                    ken_burns_zoom_in=(step_idx % 2 == 0),
                )
            )
            cursor += max(0.01, dur - cf_out)
            step_idx += 1
            if config.image_duration_mode == "even_split" and step_idx >= g:
                break
    else:
        for img in images:
            if cursor >= target - 1e-4:
                break
            remaining = target - cursor
            is_last = step_idx == g - 1
            dur = min(slide_dur, remaining) if is_last else min(slide_dur, remaining + cf)
            cf_out = cf if (not is_last and cursor + dur - cf < target - 1e-4) else 0.0
            segments.append(
                TimelineSegment(
                    kind="image",
                    source_path=img.file_path.resolve(),
                    start_sec=round(cursor, 4),
                    duration_sec=round(dur, 4),
                    crossfade_out_sec=round(cf_out, 4),
                    ken_burns_zoom_in=(step_idx % 2 == 0),
                )
            )
            cursor += max(0.01, dur - cf_out)
            step_idx += 1

        if needs_fallback and force_continue:
            last_src = segments[-1].source_path if segments else images[-1].file_path.resolve()
            tail_dur = round(max(0.0, target - cursor), 4)
            if tail_dur > 1e-4:
                segments.append(
                    TimelineSegment(
                        kind=active_fallback,
                        source_path=last_src if active_fallback == "freeze_frame" else None,
                        start_sec=round(cursor, 4),
                        duration_sec=tail_dur,
                    )
                )

    return VisualPlan(
        visual_mode="image",
        output_width=config.output_width,
        output_height=config.output_height,
        fps=config.fps,
        aspect_ratio_mode=config.aspect_ratio_mode,
        target_duration_sec=round(target, 4),
        cycle_duration_sec=cycle_duration,
        loop_visual=config.loop_visual,
        needs_fallback=needs_fallback,
        fallback_mode=active_fallback if needs_fallback else None,
        shortfall_sec=shortfall if needs_fallback else 0.0,
        segments=segments,
    )


def build_visual_plan(
    visual_mode: VisualMode,
    assets: Sequence[VisualAssetInput],
    config: VisualConfig,
    target_duration_sec: float,
    seed: int | None = None,
    force_continue: bool = False,
    fallback_mode_override: FallbackMode | None = None,
) -> VisualPlan:
    """Dispatch timeline planning to Video or Image mode planner."""
    if visual_mode == "video":
        return plan_video_timeline(
            assets=assets,
            config=config,
            target_duration_sec=target_duration_sec,
            seed=seed,
            force_continue=force_continue,
            fallback_mode_override=fallback_mode_override,
        )
    return plan_image_timeline(
        assets=assets,
        config=config,
        target_duration_sec=target_duration_sec,
        force_continue=force_continue,
        fallback_mode_override=fallback_mode_override,
    )
