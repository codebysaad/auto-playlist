"""System hardware probe and real 1-frame FFmpeg GPU/CPU encoder tester."""

from __future__ import annotations

import asyncio
import os
import platform
import shutil
import subprocess
import threading
from collections.abc import Sequence
from pathlib import Path

from app.schemas.system import EncoderProbeItem, HardwareProbeResponse

_PROBE_LOCK = threading.Lock()
_CACHED_PROBE: HardwareProbeResponse | None = None

_WINDOWS_ENCODER_PRIORITY: tuple[str, ...] = (
    "h264_nvenc",
    "h264_qsv",
    "h264_amf",
    "libx264",
)
_LINUX_ENCODER_PRIORITY: tuple[str, ...] = (
    "h264_nvenc",
    "h264_vaapi",
    "h264_qsv",
    "libx264",
)
_DEFAULT_ENCODER_PRIORITY: tuple[str, ...] = (
    "h264_nvenc",
    "h264_qsv",
    "libx264",
)


def get_candidate_encoders(os_platform: str) -> tuple[str, ...]:
    """Return ordered H.264 encoders (GPU priority -> libx264 fallback) for the host OS."""
    normalized = os_platform.strip().lower()
    if normalized.startswith("win"):
        return _WINDOWS_ENCODER_PRIORITY
    if normalized.startswith("linux"):
        return _LINUX_ENCODER_PRIORITY
    return _DEFAULT_ENCODER_PRIORITY


def run_bounded_subprocess(
    args: Sequence[str],
    timeout_sec: float = 8.0,
) -> tuple[int, str, str]:
    """Execute a CLI command without shell=True and guarantee clean pipe/process cleanup."""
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
        return -1, stdout_text, f"Process timed out after {timeout_sec:.1f}s. {stderr_text}".strip()
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()


def _summarize_stderr(stderr_text: str) -> str:
    """Extract a concise single-line reason from FFmpeg stderr output."""
    lines = [line.strip() for line in stderr_text.splitlines() if line.strip()]
    if not lines:
        return "Encoder gagal diuji pada driver aktif."
    summary = lines[-1]
    return summary[:200] if len(summary) > 200 else summary


def read_ffmpeg_version(ffmpeg_bin: str, timeout_sec: float = 5.0) -> str | None:
    """Return the first version header line emitted by ``ffmpeg -version``."""
    try:
        rc, stdout_text, _ = run_bounded_subprocess([ffmpeg_bin, "-version"], timeout_sec)
    except OSError:
        return None
    if rc != 0 or not stdout_text.strip():
        return None
    return stdout_text.splitlines()[0].strip()


def probe_single_encoder(
    ffmpeg_bin: str,
    encoder: str,
    os_platform: str,
    timeout_sec: float = 8.0,
    vaapi_device_path: Path | None = None,
) -> EncoderProbeItem:
    """Render 1 synthetic 256x256 frame to FFmpeg's null muxer to verify real driver support."""
    is_gpu = encoder != "libx264"

    if encoder == "h264_vaapi" and os_platform.strip().lower().startswith("linux"):
        render_node = vaapi_device_path if vaapi_device_path is not None else Path("/dev/dri/renderD128")
        if not render_node.exists():
            return EncoderProbeItem(
                name=encoder,
                is_gpu=True,
                available=False,
                detail=f"VAAPI render node tidak ditemukan ({render_node.as_posix()}).",
            )
        cmd = [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-vaapi_device",
            str(render_node),
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=256x256:r=30",
            "-vf",
            "format=nv12,hwupload",
            "-frames:v",
            "1",
            "-c:v",
            encoder,
            "-f",
            "null",
            "-",
        ]
    else:
        # 256x256 satisfies NVENC/QSV/AMF minimum frame size constraints while probing in <150ms.
        cmd = [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=256x256:r=30",
            "-frames:v",
            "1",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            encoder,
            "-f",
            "null",
            "-",
        ]

    try:
        rc, _, stderr_text = run_bounded_subprocess(cmd, timeout_sec=timeout_sec)
    except OSError as exc:
        return EncoderProbeItem(
            name=encoder,
            is_gpu=is_gpu,
            available=False,
            detail=f"Gagal menjalankan FFmpeg: {exc}",
        )

    if rc == 0:
        return EncoderProbeItem(
            name=encoder,
            is_gpu=is_gpu,
            available=True,
            detail="Ready (1-frame test passed)",
        )

    return EncoderProbeItem(
        name=encoder,
        is_gpu=is_gpu,
        available=False,
        detail=_summarize_stderr(stderr_text),
    )


def compute_worker_recommendations(cpu_cores: int) -> tuple[int, int]:
    """Compute safe default (max_parallel_renders, threads_per_worker) from logical CPU cores."""
    safe_cores = max(1, cpu_cores)
    recommended_parallel = max(1, min(4, safe_cores // 2))
    recommended_threads = max(1, safe_cores // recommended_parallel)
    return recommended_parallel, recommended_threads


def probe_system_hardware(
    force_refresh: bool = False,
    ffmpeg_override: str | None = None,
    ffprobe_override: str | None = None,
) -> HardwareProbeResponse:
    """Detect FFmpeg/FFprobe, logical CPU cores, and test GPU/CPU video encoders."""
    global _CACHED_PROBE

    use_cache = ffmpeg_override is None and ffprobe_override is None
    if use_cache and not force_refresh and _CACHED_PROBE is not None:
        return _CACHED_PROBE

    with _PROBE_LOCK:
        if use_cache and not force_refresh and _CACHED_PROBE is not None:
            return _CACHED_PROBE

        os_name = platform.system() or "Unknown"
        cpu_cores = max(1, os.cpu_count() or 1)
        rec_parallel, rec_threads = compute_worker_recommendations(cpu_cores)

        ffmpeg_bin = (
            ffmpeg_override if ffmpeg_override is not None else shutil.which("ffmpeg")
        )
        ffprobe_bin = (
            ffprobe_override if ffprobe_override is not None else shutil.which("ffprobe")
        )

        ffmpeg_resolved = str(Path(ffmpeg_bin).resolve()) if ffmpeg_bin else None
        ffprobe_resolved = str(Path(ffprobe_bin).resolve()) if ffprobe_bin else None

        ffmpeg_version: str | None = None
        encoders: list[EncoderProbeItem] = []

        if ffmpeg_resolved is not None:
            ffmpeg_version = read_ffmpeg_version(ffmpeg_resolved)
            if ffmpeg_version is not None:
                for encoder_name in get_candidate_encoders(os_name):
                    encoders.append(
                        probe_single_encoder(
                            ffmpeg_bin=ffmpeg_resolved,
                            encoder=encoder_name,
                            os_platform=os_name,
                        )
                    )

        ffmpeg_ok = ffmpeg_version is not None
        ffprobe_ok = False
        if ffprobe_resolved is not None:
            try:
                rc, _, _ = run_bounded_subprocess([ffprobe_resolved, "-version"], timeout_sec=5.0)
                ffprobe_ok = rc == 0
            except OSError:
                ffprobe_ok = False

        available_names = [item.name for item in encoders if item.available]
        preferred = available_names[0] if available_names else None
        gpu_ready = any(item.is_gpu and item.available for item in encoders)

        result = HardwareProbeResponse(
            os_platform=os_name,
            cpu_cores=cpu_cores,
            recommended_parallel_renders=rec_parallel,
            recommended_threads_per_worker=rec_threads,
            ffmpeg_available=ffmpeg_ok,
            ffprobe_available=ffprobe_ok,
            ffmpeg_path=ffmpeg_resolved if ffmpeg_ok else None,
            ffprobe_path=ffprobe_resolved if ffprobe_ok else None,
            ffmpeg_version=ffmpeg_version,
            encoders=encoders,
            available_encoders=available_names,
            preferred_encoder=preferred,
            gpu_acceleration_available=gpu_ready,
        )

        if use_cache:
            _CACHED_PROBE = result
        return result


def clear_hardware_probe_cache() -> None:
    """Clear the cached hardware probe result (useful in tests or driver resets)."""
    global _CACHED_PROBE
    with _PROBE_LOCK:
        _CACHED_PROBE = None


async def probe_system_hardware_async(force_refresh: bool = False) -> HardwareProbeResponse:
    """Run hardware probing in a worker thread without blocking the asyncio event loop."""
    return await asyncio.to_thread(probe_system_hardware, force_refresh)
