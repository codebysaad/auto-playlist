"""Unified visual + audio render pipeline with Effects-Path piping & GPU->CPU fallback."""

from __future__ import annotations

import logging
import os
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.core.audio_analyzer import AudioFeatures, extract_audio_features
from app.core.compositor import FrameCompositor, apply_ken_burns_frame
from app.core.visual_planner import TimelineSegment, VisualPlan
from app.utils.ffmpeg_runner import resolve_ffmpeg_binary

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RenderProgressCallbackData:
    progress_pct: float
    current_fps: float | None
    eta_sec: float | None
    encoder_used: str


def _encoder_args(encoder: str, threads: int) -> list[str]:
    """Return balanced H.264 encoder flags for CPU (libx264) or GPU encoders."""
    if encoder == "libx264":
        args = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p"]
        if threads > 0:
            args.extend(["-threads", str(threads)])
        return args
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "23", "-pix_fmt", "yuv420p"]
    if encoder == "h264_qsv":
        return ["-c:v", "h264_qsv", "-global_quality", "24", "-pix_fmt", "yuv420p"]
    if encoder == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "balanced", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p"]


def _fit_frame_aspect(
    frame: np.ndarray,
    out_w: int,
    out_h: int,
    mode: str,
) -> np.ndarray:
    """Resize/crop/pad/blur a BGR frame to locked ``(out_h, out_w, 3)`` using OpenCV."""
    h, w = frame.shape[:2]
    if w == out_w and h == out_h:
        return frame

    if mode == "fill_crop":
        scale = max(out_w / max(1, w), out_h / max(1, h))
        nw, nh = max(out_w, int(round(w * scale))), max(out_h, int(round(h * scale)))
        resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x0 = (nw - out_w) // 2
        y0 = (nh - out_h) // 2
        return resized[y0 : y0 + out_h, x0 : x0 + out_w].copy()

    scale = min(out_w / max(1, w), out_h / max(1, h))
    fw, fh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    fg = cv2.resize(frame, (fw, fh), interpolation=cv2.INTER_LINEAR)
    if mode == "fit_black":
        canvas = np.zeros((out_h, out_w, 3), dtype=np.uint8)
    else:
        bg_scale = max(out_w / max(1, w), out_h / max(1, h))
        bw, bh = max(out_w, int(round(w * bg_scale))), max(out_h, int(round(h * bg_scale)))
        bg_big = cv2.resize(frame, (bw, bh), interpolation=cv2.INTER_LINEAR)
        bx0, by0 = (bw - out_w) // 2, (bh - out_h) // 2
        canvas = cv2.GaussianBlur(
            bg_big[by0 : by0 + out_h, bx0 : bx0 + out_w], (0, 0), sigmaX=21.0, sigmaY=21.0
        )
    ox = (out_w - fw) // 2
    oy = (out_h - fh) // 2
    canvas[oy : oy + fh, ox : ox + fw] = fg
    return canvas


def _load_image_bgr(path: Path) -> np.ndarray:
    raw = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Gagal membaca gambar: {path.name}")
    return img


def _iter_plan_frames(
    plan: VisualPlan,
    ken_burns_enabled: bool,
    cancel_event: threading.Event | None = None,
):
    """Yield BGR uint8 frames of shape (H, W, 3) covering plan.target_duration_sec."""
    w, h, fps = plan.output_width, plan.output_height, plan.fps
    total_frames = max(1, int(round(plan.target_duration_sec * fps)))
    emitted = 0
    last_frame = np.zeros((h, w, 3), dtype=np.uint8)

    image_cache: dict[str, np.ndarray] = {}

    for seg in plan.segments:
        if emitted >= total_frames:
            break
        if cancel_event is not None and cancel_event.is_set():
            break
        seg_frames = max(1, int(round(seg.duration_sec * fps)))
        seg_frames = min(seg_frames, total_frames - emitted)

        if seg.kind == "black_screen":
            black = np.zeros((h, w, 3), dtype=np.uint8)
            for _ in range(seg_frames):
                if cancel_event is not None and cancel_event.is_set():
                    return
                last_frame = black
                emitted += 1
                yield black
            continue

        if seg.kind == "freeze_frame":
            for _ in range(seg_frames):
                if cancel_event is not None and cancel_event.is_set():
                    return
                emitted += 1
                yield last_frame
            continue

        if seg.kind == "image" and seg.source_path is not None:
            key = str(seg.source_path)
            base_img = image_cache.get(key)
            if base_img is None:
                loaded = _load_image_bgr(seg.source_path)
                base_img = _fit_frame_aspect(loaded, w, h, plan.aspect_ratio_mode)
                image_cache[key] = base_img
            for i in range(seg_frames):
                if cancel_event is not None and cancel_event.is_set():
                    return
                progress = i / max(1, seg_frames - 1)
                frame = (
                    apply_ken_burns_frame(base_img, progress, w, h, zoom_in=seg.ken_burns_zoom_in)
                    if ken_burns_enabled
                    else base_img
                )
                last_frame = frame
                emitted += 1
                yield frame
            continue

        if seg.kind == "video" and seg.source_path is not None:
            cap = cv2.VideoCapture(str(seg.source_path))
            try:
                for _ in range(seg_frames):
                    if cancel_event is not None and cancel_event.is_set():
                        return
                    ok, raw_frame = cap.read()
                    if not ok or raw_frame is None:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ok, raw_frame = cap.read()
                    frame = (
                        _fit_frame_aspect(raw_frame, w, h, plan.aspect_ratio_mode)
                        if ok and raw_frame is not None
                        else last_frame
                    )
                    last_frame = frame
                    emitted += 1
                    yield frame
            finally:
                cap.release()

    while emitted < total_frames:
        if cancel_event is not None and cancel_event.is_set():
            return
        emitted += 1
        yield last_frame


def render_plan_with_audio(
    plan: VisualPlan,
    master_audio_path: Path,
    output_mp4_path: Path,
    encoder: str = "libx264",
    threads: int = 2,
    ken_burns_enabled: bool = True,
    compositor: FrameCompositor | None = None,
    audio_start_sec: float = 0.0,
    audio_features: AudioFeatures | None = None,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[RenderProgressCallbackData], None] | None = None,
    allow_cpu_fallback: bool = True,
    ffmpeg_bin: str | None = None,
) -> str:
    """Pipe frames + master audio into FFmpeg and return the encoder name that succeeded."""
    ffmpeg_exe = ffmpeg_bin if ffmpeg_bin is not None else resolve_ffmpeg_binary()
    output_mp4_path.parent.mkdir(parents=True, exist_ok=True)

    features = audio_features
    if features is None and compositor is not None and not compositor.is_empty:
        features = extract_audio_features(master_audio_path, fps=plan.fps)

    candidates = [encoder]
    if allow_cpu_fallback and encoder != "libx264":
        candidates.append("libx264")

    last_error = ""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    if os.name == "nt":
        creationflags |= getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

    total_frames = max(1, int(round(plan.target_duration_sec * plan.fps)))

    for active_enc in candidates:
        cmd = [
            ffmpeg_exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{plan.output_width}x{plan.output_height}",
            "-r",
            str(plan.fps),
            "-i",
            "pipe:0",
        ]
        if audio_start_sec > 0.0:
            cmd.extend(["-ss", f"{audio_start_sec:.3f}"])
        cmd.extend(
            [
                "-i",
                str(master_audio_path.resolve()),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                *_encoder_args(active_enc, threads),
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-movflags",
                "+faststart",
                "-shortest",
                str(output_mp4_path.resolve()),
            ]
        )

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            shell=False,
            creationflags=creationflags,
        )
        broken = False
        try:
            assert proc.stdin is not None
            frame_offset = int(round(audio_start_sec * plan.fps))
            for idx, frame in enumerate(
                _iter_plan_frames(plan, ken_burns_enabled=ken_burns_enabled, cancel_event=cancel_event)
            ):
                if cancel_event is not None and cancel_event.is_set():
                    proc.terminate()
                    try:
                        proc.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                    raise InterruptedError("Render dibatalkan oleh pengguna.")

                out_frame = (
                    compositor.process_frame(frame, frame_offset + idx, plan.fps, features)
                    if compositor is not None and not compositor.is_empty
                    else frame
                )
                try:
                    proc.stdin.write(out_frame.tobytes())
                except BrokenPipeError:
                    broken = True
                    break

                if on_progress is not None and (idx == 0 or (idx + 1) % max(1, plan.fps // 2) == 0 or idx + 1 == total_frames):
                    pct = min(99.5, ((idx + 1) / total_frames) * 100.0)
                    on_progress(
                        RenderProgressCallbackData(
                            progress_pct=round(pct, 2),
                            current_fps=float(plan.fps),
                            eta_sec=round(max(0.0, (total_frames - (idx + 1)) / max(1, plan.fps)), 1),
                            encoder_used=active_enc,
                        )
                    )
        finally:
            if proc.stdin is not None and not proc.stdin.closed:
                try:
                    proc.stdin.close()
                except OSError:
                    pass

        stderr_bytes = proc.stderr.read() if proc.stderr is not None else b""
        if proc.stderr is not None:
            proc.stderr.close()
        rc = proc.wait()

        if rc == 0 and not broken and output_mp4_path.is_file():
            if on_progress is not None:
                on_progress(
                    RenderProgressCallbackData(
                        progress_pct=100.0,
                        current_fps=float(plan.fps),
                        eta_sec=0.0,
                        encoder_used=active_enc,
                    )
                )
            return active_enc

        last_error = stderr_bytes.decode("utf-8", errors="replace").strip()
        logger.warning("Encoder '%s' failed (rc=%s): %s", active_enc, rc, last_error)

    raise RuntimeError(f"Render video gagal pada semua encoder: {last_error}")
