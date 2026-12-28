"""Two-pass EBU R128 LUFS audio analyzer, crossfade builder, and timestamp exporter."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.playlist_gen import clamp_transition_crossfade
from app.db.models import MediaAsset
from app.utils.ffmpeg_runner import resolve_ffmpeg_binary, run_media_subprocess

_JSON_BLOCK_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


@dataclass(frozen=True, slots=True)
class LufsMeasurement:
    """Pass-1 EBU R128 loudness metrics required for linear pass-2 normalization."""

    input_i: float
    input_tp: float
    input_lra: float
    input_thresh: float
    target_offset: float
    target_lufs: float
    true_peak_dbtp: float

    def to_dict(self) -> dict[str, float]:
        return {
            "input_i": self.input_i,
            "input_tp": self.input_tp,
            "input_lra": self.input_lra,
            "input_thresh": self.input_thresh,
            "target_offset": self.target_offset,
            "target_lufs": self.target_lufs,
            "true_peak_dbtp": self.true_peak_dbtp,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LufsMeasurement:
        return cls(
            input_i=float(data["input_i"]),
            input_tp=float(data["input_tp"]),
            input_lra=float(data["input_lra"]),
            input_thresh=float(data["input_thresh"]),
            target_offset=float(data["target_offset"]),
            target_lufs=float(data["target_lufs"]),
            true_peak_dbtp=float(data["true_peak_dbtp"]),
        )


@dataclass(frozen=True, slots=True)
class AudioTrackInput:
    """Resolved local audio track descriptor fed into the mastering pipeline."""

    asset_id: str
    file_path: Path
    file_name: str
    file_hash: str
    duration_sec: float
    lufs: LufsMeasurement | None = None

    @property
    def title(self) -> str:
        return Path(self.file_name).stem


@dataclass(frozen=True, slots=True)
class TracklistEntry:
    """Computed post-crossfade timestamp entry for a single track."""

    index: int
    title: str
    file_name: str
    start_sec: float
    end_sec: float
    duration_sec: float
    crossfade_in_sec: float
    crossfade_out_sec: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "title": self.title,
            "file_name": self.file_name,
            "start_sec": round(self.start_sec, 3),
            "end_sec": round(self.end_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "crossfade_in_sec": round(self.crossfade_in_sec, 3),
            "crossfade_out_sec": round(self.crossfade_out_sec, 3),
        }


@dataclass(frozen=True, slots=True)
class MasterAudioResult:
    """Artifacts emitted by building a normalized crossfaded master WAV + tracklists."""

    master_wav_path: Path
    total_duration_sec: float
    entries: list[TracklistEntry]
    txt_content: str
    json_payload: dict[str, Any]


def parse_loudnorm_json(stderr_text: str) -> dict[str, float]:
    """Extract numeric loudnorm measurements emitted by FFmpeg ``print_format=json``."""
    match = _JSON_BLOCK_RE.search(stderr_text)
    if match is None:
        raise ValueError("Output JSON loudnorm tidak ditemukan pada stderr FFmpeg.")
    raw = json.loads(match.group(0))
    required = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    parsed: dict[str, float] = {}
    for key in required:
        val_str = str(raw.get(key, "")).strip()
        if val_str.lower() in ("-inf", "inf", "nan", ""):
            # Silent tracks cannot be linearly normalized; use neutral fallback values.
            parsed[key] = -70.0 if key in ("input_i", "input_thresh") else 0.0
        else:
            parsed[key] = float(val_str)
    return parsed


def analyze_track_lufs_pass1(
    file_path: Path,
    target_lufs: float = -14.0,
    true_peak_dbtp: float = -1.0,
    ffmpeg_bin: str | None = None,
    timeout_sec: float = 120.0,
) -> LufsMeasurement:
    """Run FFmpeg pass-1 EBU R128 loudness analysis for a single local audio file."""
    resolved = file_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"File audio tidak ditemukan: {resolved}")

    ffmpeg_exe = ffmpeg_bin if ffmpeg_bin is not None else resolve_ffmpeg_binary()
    filter_expr = f"loudnorm=I={target_lufs:.2f}:TP={true_peak_dbtp:.2f}:LRA=11:print_format=json"
    cmd = [
        ffmpeg_exe,
        "-hide_banner",
        "-nostdin",
        "-i",
        str(resolved),
        "-af",
        filter_expr,
        "-f",
        "null",
        "-",
    ]
    rc, _, stderr_text = run_media_subprocess(cmd, timeout_sec=timeout_sec)
    if rc != 0:
        raise RuntimeError(f"Analisis LUFS gagal untuk '{resolved.name}': {stderr_text.strip()}")

    metrics = parse_loudnorm_json(stderr_text)
    return LufsMeasurement(
        input_i=metrics["input_i"],
        input_tp=metrics["input_tp"],
        input_lra=metrics["input_lra"],
        input_thresh=metrics["input_thresh"],
        target_offset=metrics["target_offset"],
        target_lufs=round(target_lufs, 2),
        true_peak_dbtp=round(true_peak_dbtp, 2),
    )


def _cached_lufs_matches(
    raw_json: str | None,
    target_lufs: float,
    true_peak_dbtp: float,
) -> LufsMeasurement | None:
    if not raw_json:
        return None
    try:
        parsed = json.loads(raw_json)
        if not isinstance(parsed, dict):
            return None
        measurement = LufsMeasurement.from_dict(parsed)
    except (KeyError, ValueError, TypeError, json.JSONDecodeError):
        return None

    if (
        abs(measurement.target_lufs - target_lufs) < 0.05
        and abs(measurement.true_peak_dbtp - true_peak_dbtp) < 0.05
    ):
        return measurement
    return None


async def get_or_analyze_lufs_cached(
    session: AsyncSession,
    asset: MediaAsset,
    target_lufs: float = -14.0,
    true_peak_dbtp: float = -1.0,
    ffmpeg_bin: str | None = None,
) -> tuple[LufsMeasurement, bool]:
    """Return cached pass-1 LUFS metrics for ``asset.file_hash`` or run FFmpeg and persist."""
    import asyncio

    # 1. Check asset row itself.
    cached = _cached_lufs_matches(asset.lufs_json, target_lufs, true_peak_dbtp)
    if cached is not None:
        return cached, True

    # 2. Check any other MediaAsset row sharing the exact SHA-256 hash.
    stmt = select(MediaAsset.lufs_json).where(
        MediaAsset.file_hash == asset.file_hash,
        MediaAsset.lufs_json.is_not(None),
    )
    for row_json in (await session.scalars(stmt)).all():
        other = _cached_lufs_matches(row_json, target_lufs, true_peak_dbtp)
        if other is not None:
            asset.lufs_json = json.dumps(other.to_dict())
            await session.commit()
            return other, True

    # 3. Miss: run FFmpeg pass-1 off the asyncio event loop.
    measured = await asyncio.to_thread(
        analyze_track_lufs_pass1,
        Path(asset.file_path),
        target_lufs,
        true_peak_dbtp,
        ffmpeg_bin,
    )
    asset.lufs_json = json.dumps(measured.to_dict())
    await session.commit()
    return measured, False


def compute_tracklist_timestamps(
    tracks: Sequence[AudioTrackInput],
    requested_crossfade_sec: float,
) -> tuple[list[TracklistEntry], list[float], float]:
    """Compute exact start/end times and clamped crossfades per ALGORITHMS.md Section 2.3."""
    if not tracks:
        return [], [], 0.0

    crossfades: list[float] = []
    for idx in range(len(tracks) - 1):
        crossfades.append(
            clamp_transition_crossfade(
                requested_crossfade_sec,
                tracks[idx].duration_sec,
                tracks[idx + 1].duration_sec,
            )
        )

    entries: list[TracklistEntry] = []
    cursor = 0.0
    for idx, track in enumerate(tracks):
        cf_in = crossfades[idx - 1] if idx > 0 else 0.0
        cf_out = crossfades[idx] if idx < len(crossfades) else 0.0
        start_sec = cursor
        end_sec = start_sec + track.duration_sec
        entries.append(
            TracklistEntry(
                index=idx + 1,
                title=track.title,
                file_name=track.file_name,
                start_sec=round(start_sec, 4),
                end_sec=round(end_sec, 4),
                duration_sec=round(track.duration_sec, 4),
                crossfade_in_sec=round(cf_in, 4),
                crossfade_out_sec=round(cf_out, 4),
            )
        )
        if idx < len(crossfades):
            cursor = start_sec + track.duration_sec - cf_out

    total_duration = round(max(0.0, entries[-1].end_sec), 4)
    return entries, crossfades, total_duration


def format_chapter_timestamp(seconds: float, use_hours: bool) -> str:
    """Format timestamp as ``MM:SS`` (< 1h) or ``HH:MM:SS`` (>= 1h)."""
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if use_hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def build_tracklist_exports(
    variation_name: str,
    sequence_hash: str,
    entries: Sequence[TracklistEntry],
    total_duration_sec: float,
    target_lufs: float,
    crossfade_sec: float,
) -> tuple[str, dict[str, Any]]:
    """Generate chapter-formatted ``.txt`` string and metadata-rich ``.json`` dict."""
    use_hours = total_duration_sec >= 3600.0
    txt_lines = [
        f"{format_chapter_timestamp(entry.start_sec, use_hours)} - {entry.title}"
        for entry in entries
    ]
    txt_content = "\n".join(txt_lines) + ("\n" if txt_lines else "")
    json_payload: dict[str, Any] = {
        "variation_name": variation_name,
        "sequence_hash": sequence_hash,
        "total_duration_sec": round(total_duration_sec, 3),
        "target_lufs": round(target_lufs, 2),
        "crossfade_sec": round(crossfade_sec, 2),
        "tracks": [entry.to_dict() for entry in entries],
    }
    return txt_content, json_payload


def _build_pass2_loudnorm_filter(
    lufs: LufsMeasurement | None,
    target_lufs: float,
    true_peak_dbtp: float,
) -> str:
    """Construct FFmpeg pass-2 linear loudnorm + 48kHz stereo format chain."""
    if lufs is None or lufs.input_i <= -69.0:
        return "aformat=sample_rates=48000:channel_layouts=stereo"
    return (
        f"loudnorm=I={target_lufs:.2f}:TP={true_peak_dbtp:.2f}:LRA=11"
        f":measured_I={lufs.input_i:.2f}:measured_TP={lufs.input_tp:.2f}"
        f":measured_LRA={lufs.input_lra:.2f}:measured_thresh={lufs.input_thresh:.2f}"
        f":offset={lufs.target_offset:.2f}:linear=true"
        ",aformat=sample_rates=48000:channel_layouts=stereo"
    )


def build_master_audio_wav(
    tracks: Sequence[AudioTrackInput],
    output_wav_path: Path,
    variation_name: str,
    sequence_hash: str,
    target_lufs: float = -14.0,
    true_peak_dbtp: float = -1.0,
    crossfade_sec: float = 3.0,
    ffmpeg_bin: str | None = None,
    threads: int = 0,
    timeout_sec: float = 600.0,
) -> MasterAudioResult:
    """Normalize tracks (two-pass linear EBU R128) and join them with triangular acrossfade."""
    if not tracks:
        raise ValueError("Daftar track untuk mastering audio tidak boleh kosong.")

    ffmpeg_exe = ffmpeg_bin if ffmpeg_bin is not None else resolve_ffmpeg_binary()
    output_wav_path.parent.mkdir(parents=True, exist_ok=True)

    # Ensure every track has pass-1 LUFS metrics.
    resolved_tracks: list[AudioTrackInput] = []
    for t in tracks:
        metrics = t.lufs
        if metrics is None:
            metrics = analyze_track_lufs_pass1(
                t.file_path,
                target_lufs=target_lufs,
                true_peak_dbtp=true_peak_dbtp,
                ffmpeg_bin=ffmpeg_exe,
            )
        resolved_tracks.append(
            AudioTrackInput(
                asset_id=t.asset_id,
                file_path=t.file_path.resolve(),
                file_name=t.file_name,
                file_hash=t.file_hash,
                duration_sec=t.duration_sec,
                lufs=metrics,
            )
        )

    entries, crossfades, total_duration = compute_tracklist_timestamps(
        resolved_tracks, requested_crossfade_sec=crossfade_sec
    )
    txt_content, json_payload = build_tracklist_exports(
        variation_name=variation_name,
        sequence_hash=sequence_hash,
        entries=entries,
        total_duration_sec=total_duration,
        target_lufs=target_lufs,
        crossfade_sec=crossfade_sec,
    )

    filter_parts: list[str] = []
    cmd: list[str] = [ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if threads > 0:
        cmd.extend(["-threads", str(threads)])

    for idx, track in enumerate(resolved_tracks):
        cmd.extend(["-i", str(track.file_path)])
        ln_filter = _build_pass2_loudnorm_filter(track.lufs, target_lufs, true_peak_dbtp)
        filter_parts.append(f"[{idx}:a]{ln_filter}[a{idx}]")

    if len(resolved_tracks) == 1:
        out_label = "[a0]"
    else:
        prev_label = "[a0]"
        for idx in range(len(resolved_tracks) - 1):
            cf = crossfades[idx]
            next_label = f"[a{idx + 1}]"
            merged_label = f"[m{idx}]" if idx < len(resolved_tracks) - 2 else "[aout]"
            if cf > 0.01:
                filter_parts.append(
                    f"{prev_label}{next_label}acrossfade=d={cf:.4f}:c1=tri:c2=tri{merged_label}"
                )
            else:
                filter_parts.append(f"{prev_label}{next_label}concat=n=2:v=0:a=1{merged_label}")
            prev_label = merged_label
        out_label = "[aout]"

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            out_label,
            "-c:a",
            "pcm_s16le",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(output_wav_path.resolve()),
        ]
    )

    rc, _, stderr_text = run_media_subprocess(cmd, timeout_sec=timeout_sec)
    if rc != 0 or not output_wav_path.is_file():
        raise RuntimeError(f"Pembuatan master audio WAV gagal: {stderr_text.strip()}")

    return MasterAudioResult(
        master_wav_path=output_wav_path.resolve(),
        total_duration_sec=total_duration,
        entries=entries,
        txt_content=txt_content,
        json_payload=json_payload,
    )


def write_tracklist_files(
    result: MasterAudioResult,
    txt_path: Path,
    json_path: Path,
) -> tuple[Path, Path]:
    """Persist ``.txt`` chapter list and ``.json`` metadata next to the rendered video."""
    txt_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    txt_path.write_text(result.txt_content, encoding="utf-8")
    json_path.write_text(
        json.dumps(result.json_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return txt_path.resolve(), json_path.resolve()
