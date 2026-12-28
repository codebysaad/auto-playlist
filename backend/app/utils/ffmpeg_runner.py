"""Safe FFmpeg/FFprobe subprocess wrapper, metadata prober, and progress parser."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np

MediaCategory = Literal["audio", "video", "image"]


@dataclass(frozen=True, slots=True)
class ProbeMetadata:
    """Validated technical metadata extracted from a local media file."""

    media_type: MediaCategory
    duration_sec: float | None
    width: int | None
    height: int | None
    fps: float | None
    has_audio_stream: bool
    has_video_stream: bool


@dataclass(frozen=True, slots=True)
class FFmpegProgressSnapshot:
    """Parsed telemetry emitted by FFmpeg ``-progress pipe:1`` output."""

    out_time_sec: float
    progress_pct: float
    current_fps: float | None
    eta_sec: float | None
    is_finished: bool


class FFmpegProgressParser:
    """Stateful parser for FFmpeg ``key=value`` progress stream lines."""

    def __init__(self, total_duration_sec: float) -> None:
        self._total_duration_sec = max(0.001, float(total_duration_sec))
        self._out_time_sec: float = 0.0
        self._current_fps: float | None = None
        self._speed: float | None = None

    def feed_line(self, line: str) -> FFmpegProgressSnapshot | None:
        """Feed one stdout line from ``-progress pipe:1``; emit snapshot on ``progress=``."""
        stripped = line.strip()
        if "=" not in stripped:
            return None

        key, raw_val = stripped.split("=", 1)
        key = key.strip()
        val = raw_val.strip()

        if key in ("out_time_us", "out_time_ms"):
            try:
                micros = int(val)
                if micros >= 0:
                    self._out_time_sec = micros / 1_000_000.0
            except ValueError:
                pass
        elif key == "fps":
            try:
                fps_val = float(val)
                self._current_fps = fps_val if fps_val > 0.0 else None
            except ValueError:
                pass
        elif key == "speed":
            cleaned_speed = val.rstrip("x").strip()
            try:
                spd = float(cleaned_speed)
                self._speed = spd if spd > 0.0 else None
            except ValueError:
                pass
        elif key == "progress":
            is_done = val == "end"
            pct = (
                100.0
                if is_done
                else min(99.9, max(0.0, (self._out_time_sec / self._total_duration_sec) * 100.0))
            )
            remaining_sec = max(0.0, self._total_duration_sec - self._out_time_sec)
            eta: float | None = None
            if is_done:
                eta = 0.0
            elif self._speed is not None and self._speed > 0.001:
                eta = round(remaining_sec / self._speed, 2)

            return FFmpegProgressSnapshot(
                out_time_sec=round(self._out_time_sec, 3),
                progress_pct=round(pct, 2),
                current_fps=self._current_fps,
                eta_sec=eta,
                is_finished=is_done,
            )

        return None


def resolve_ffmpeg_binary(override: str | None = None) -> str:
    """Locate the ``ffmpeg`` binary in PATH or raise a structured AppError."""
    from app.main import AppError

    candidate = override if override is not None else shutil.which("ffmpeg")
    if not candidate:
        raise AppError(
            error_code="FFMPEG_NOT_FOUND",
            message="Binary 'ffmpeg' tidak ditemukan di PATH sistem.",
            status_code=503,
        )
    return str(Path(candidate).resolve())


def resolve_ffprobe_binary(override: str | None = None) -> str:
    """Locate the ``ffprobe`` binary in PATH or raise a structured AppError."""
    from app.main import AppError

    candidate = override if override is not None else shutil.which("ffprobe")
    if not candidate:
        raise AppError(
            error_code="FFPROBE_NOT_FOUND",
            message="Binary 'ffprobe' tidak ditemukan di PATH sistem.",
            status_code=503,
        )
    return str(Path(candidate).resolve())


def run_media_subprocess(
    args: Sequence[str],
    timeout_sec: float = 30.0,
) -> tuple[int, str, str]:
    """Execute FFmpeg/FFprobe safely without shell=True and guarantee pipe cleanup."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(
        list(args),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        creationflags=creationflags,
    )
    try:
        stdout_text, stderr_text = proc.communicate(timeout=timeout_sec)
        return proc.returncode, stdout_text, stderr_text
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            stdout_text, stderr_text = proc.communicate(timeout=1.5)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout_text, stderr_text = proc.communicate()
        return -1, stdout_text, f"Subprocess timed out after {timeout_sec:.1f}s."
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()


def parse_frame_rate(raw_rate: str | None) -> float | None:
    """Convert FFprobe rational frame rate strings (e.g. '30000/1001') to float FPS."""
    if not raw_rate:
        return None
    cleaned = raw_rate.strip()
    if "/" in cleaned:
        num_str, den_str = cleaned.split("/", 1)
        try:
            num = float(num_str)
            den = float(den_str)
            if den > 0.0 and num > 0.0:
                return round(num / den, 4)
        except ValueError:
            return None
        return None
    try:
        val = float(cleaned)
        return round(val, 4) if val > 0.0 else None
    except ValueError:
        return None


def _parse_positive_float(raw: Any) -> float | None:
    if raw is None:
        return None
    try:
        val = float(raw)
        return val if val > 0.0 else None
    except (TypeError, ValueError):
        return None


def _decode_image_dimensions_opencv(file_path: Path) -> tuple[int, int] | None:
    """Fallback/verify static image dimensions via OpenCV using Unicode-safe np.fromfile."""
    try:
        raw_bytes = np.fromfile(str(file_path), dtype=np.uint8)
        if raw_bytes.size == 0:
            return None
        img = cv2.imdecode(raw_bytes, cv2.IMREAD_UNCHANGED)
        if img is None or img.ndim < 2:
            return None
        height, width = int(img.shape[0]), int(img.shape[1])
        return (width, height) if width > 0 and height > 0 else None
    except Exception:
        return None


def probe_media_file(
    file_path: Path,
    expected_type: MediaCategory,
    ffprobe_bin: str | None = None,
    timeout_sec: float = 20.0,
) -> ProbeMetadata:
    """Inspect a local media file using FFprobe (and OpenCV for images) and validate streams."""
    resolved_file = file_path.resolve()
    if not resolved_file.is_file() or resolved_file.stat().st_size == 0:
        raise ValueError(f"File kosong atau tidak ditemukan: {resolved_file}")

    if expected_type == "image":
        dims = _decode_image_dimensions_opencv(resolved_file)
        if dims is None:
            raise ValueError(f"Gambar tidak valid atau rusak: {resolved_file.name}")
        width, height = dims
        return ProbeMetadata(
            media_type="image",
            duration_sec=None,
            width=width,
            height=height,
            fps=None,
            has_audio_stream=False,
            has_video_stream=True,
        )

    ffprobe_exe = ffprobe_bin if ffprobe_bin is not None else resolve_ffprobe_binary()
    cmd = [
        ffprobe_exe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(resolved_file),
    ]
    rc, stdout_text, stderr_text = run_media_subprocess(cmd, timeout_sec=timeout_sec)
    if rc != 0 or not stdout_text.strip():
        raise ValueError(f"FFprobe gagal membaca '{resolved_file.name}': {stderr_text.strip()}")

    try:
        payload = json.loads(stdout_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Output JSON FFprobe tidak valid untuk '{resolved_file.name}'") from exc

    streams: list[dict[str, Any]] = payload.get("streams", []) or []
    fmt: dict[str, Any] = payload.get("format", {}) or {}
    format_duration = _parse_positive_float(fmt.get("duration"))

    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    video_streams = [
        s
        for s in streams
        if s.get("codec_type") == "video"
        and int((s.get("disposition") or {}).get("attached_pic", 0)) == 0
    ]

    if expected_type == "audio":
        if not audio_streams:
            raise ValueError(f"File audio '{resolved_file.name}' tidak memiliki stream audio.")
        stream_dur = _parse_positive_float(audio_streams[0].get("duration"))
        duration = stream_dur if stream_dur is not None else format_duration
        if duration is None or duration <= 0.0:
            raise ValueError(f"Durasi audio tidak valid pada '{resolved_file.name}'.")
        return ProbeMetadata(
            media_type="audio",
            duration_sec=round(duration, 4),
            width=None,
            height=None,
            fps=None,
            has_audio_stream=True,
            has_video_stream=bool(video_streams),
        )

    # expected_type == "video"
    if not video_streams:
        raise ValueError(f"File video '{resolved_file.name}' tidak memiliki stream video.")
    vstream = video_streams[0]
    width = int(vstream.get("width") or 0)
    height = int(vstream.get("height") or 0)
    if width <= 0 or height <= 0:
        raise ValueError(f"Resolusi video tidak valid pada '{resolved_file.name}'.")

    stream_dur = _parse_positive_float(vstream.get("duration"))
    duration = stream_dur if stream_dur is not None else format_duration
    if duration is None or duration <= 0.0:
        raise ValueError(f"Durasi video tidak valid pada '{resolved_file.name}'.")

    fps = parse_frame_rate(vstream.get("avg_frame_rate")) or parse_frame_rate(
        vstream.get("r_frame_rate")
    )
    if fps is None:
        fps = 30.0

    return ProbeMetadata(
        media_type="video",
        duration_sec=round(duration, 4),
        width=width,
        height=height,
        fps=fps,
        has_audio_stream=bool(audio_streams),
        has_video_stream=True,
    )
