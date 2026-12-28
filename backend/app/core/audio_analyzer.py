"""Offline vectorized STFT/FFT audio feature extractor & deterministic Timer LFO."""

from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from scipy.signal import resample_poly

from app.utils.ffmpeg_runner import resolve_ffmpeg_binary, run_media_subprocess

WaveformType = Literal["sine", "triangle", "square", "sawtooth"]

TARGET_SAMPLE_RATE = 22050
FFT_WINDOW_SIZE = 2048


@dataclass(frozen=True, slots=True)
class AudioFeatures:
    """Normalized [0.0, 1.0] per-frame audio features aligned to target video FPS."""

    fps: float
    frame_count: int
    sub_bass: np.ndarray
    bass: np.ndarray
    mid: np.ndarray
    high: np.ndarray
    rms: np.ndarray
    onset_pulse: np.ndarray
    spectrum_bands: np.ndarray  # shape: (frame_count, 32)

    def signal_for_frame(self, frame_idx: int, band: str = "bass") -> float:
        idx = min(max(0, frame_idx), self.frame_count - 1)
        arr = getattr(self, band, self.bass)
        if not isinstance(arr, np.ndarray) or arr.ndim != 1:
            return float(self.bass[idx])
        return float(arr[idx])


def _normalize_array(arr: np.ndarray) -> np.ndarray:
    """Scale non-negative array into [0.0, 1.0] safely using 99th percentile."""
    if arr.size == 0:
        return np.zeros(0, dtype=np.float32)
    clean = np.maximum(0.0, arr.astype(np.float32))
    peak = float(np.percentile(clean, 99.0))
    if peak <= 1e-7:
        return np.zeros_like(clean, dtype=np.float32)
    return np.clip(clean / peak, 0.0, 1.0).astype(np.float32)


def apply_attack_release(
    signal: np.ndarray,
    attack: float = 0.6,
    release: float = 0.2,
) -> np.ndarray:
    """Smooth a 1D envelope using asymmetric attack/release coefficients."""
    if signal.size == 0:
        return np.zeros(0, dtype=np.float32)
    a_att = float(np.clip(attack, 0.01, 1.0))
    a_rel = float(np.clip(release, 0.01, 1.0))
    out = np.empty_like(signal, dtype=np.float32)
    prev = float(signal[0])
    out[0] = prev
    for i in range(1, signal.shape[0]):
        x = float(signal[i])
        alpha = a_att if x >= prev else a_rel
        prev = (alpha * x) + ((1.0 - alpha) * prev)
        out[i] = prev
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def _load_wav_mono_float32(wav_path: Path, target_sr: int = TARGET_SAMPLE_RATE) -> np.ndarray:
    """Read PCM WAV directly via stdlib ``wave`` (with FFmpeg fallback for other formats)."""
    resolved = wav_path.resolve()
    try:
        with wave.open(str(resolved), "rb") as wf:
            n_ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sw == 4:
            samples = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        elif sw == 1:
            samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        else:
            raise ValueError(f"Unsupported sample width: {sw}")

        if n_ch > 1:
            samples = samples.reshape(-1, n_ch).mean(axis=1)
        if sr != target_sr and samples.size > 0:
            samples = resample_poly(samples, target_sr, sr).astype(np.float32)
        return samples.astype(np.float32)
    except Exception:
        # Decode any non-PCM input to temp mono 22.05kHz PCM via FFmpeg pipe.
        import subprocess

        ffmpeg_bin = resolve_ffmpeg_binary()
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-i",
                str(resolved),
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(target_sr),
                "-f",
                "f32le",
                "-",
            ],
            capture_output=True,
            check=False,
            shell=False,
        )
        if proc.returncode != 0 or not proc.stdout:
            return np.zeros(0, dtype=np.float32)
        return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def extract_features_from_samples(
    samples: np.ndarray,
    fps: float,
    sample_rate: int = TARGET_SAMPLE_RATE,
    n_fft: int = FFT_WINDOW_SIZE,
    band_bins: int = 32,
    attack: float = 0.65,
    release: float = 0.18,
) -> AudioFeatures:
    """Compute STFT band energies, RMS, and onset pulse from mono float32 audio samples."""
    safe_fps = max(1.0, float(fps))
    hop = max(1, int(round(sample_rate / safe_fps)))

    if samples.size == 0:
        zeros = np.zeros(1, dtype=np.float32)
        return AudioFeatures(
            fps=safe_fps,
            frame_count=1,
            sub_bass=zeros,
            bass=zeros.copy(),
            mid=zeros.copy(),
            high=zeros.copy(),
            rms=zeros.copy(),
            onset_pulse=zeros.copy(),
            spectrum_bands=np.zeros((1, band_bins), dtype=np.float32),
        )

    pad_len = n_fft // 2
    padded = np.pad(samples.astype(np.float32), (pad_len, pad_len), mode="constant")
    frame_count = max(1, int(np.ceil(samples.size / hop)))

    # Ensure buffer can hold all strided windows cleanly.
    needed_len = ((frame_count - 1) * hop) + n_fft
    if padded.size < needed_len:
        padded = np.pad(padded, (0, needed_len - padded.size), mode="constant")

    # Vectorized sliding window view (zero Python frame loop).
    strides = (padded.strides[0] * hop, padded.strides[0])
    frames = np.lib.stride_tricks.as_strided(padded, shape=(frame_count, n_fft), strides=strides)
    window = np.hanning(n_fft).astype(np.float32)
    windowed = frames * window
    spectrum = np.abs(np.fft.rfft(windowed, axis=1)).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)

    def band_energy(f_lo: float, f_hi: float) -> np.ndarray:
        mask = (freqs >= f_lo) & (freqs < f_hi)
        if not np.any(mask):
            return np.zeros(frame_count, dtype=np.float32)
        return spectrum[:, mask].mean(axis=1)

    raw_sub = band_energy(20.0, 60.0)
    raw_bass = band_energy(60.0, 250.0)
    raw_mid = band_energy(250.0, 2000.0)
    raw_high = band_energy(2000.0, 10000.0)
    raw_rms = np.sqrt(np.mean(frames * frames, axis=1)).astype(np.float32)

    # Positive spectral flux with adaptive moving average threshold (0.5s window).
    diff = np.diff(spectrum, axis=0, prepend=spectrum[:1])
    flux = np.sum(np.maximum(0.0, diff), axis=1).astype(np.float32)
    win_len = max(3, int(round(0.5 * safe_fps)))
    kernel = np.ones(win_len, dtype=np.float32) / float(win_len)
    moving_avg = np.convolve(flux, kernel, mode="same")
    raw_onset = np.maximum(0.0, flux - (moving_avg * 1.15))

    # 32 log-spaced spectrum bars covering 40 Hz .. 12000 Hz.
    edges = np.geomspace(40.0, min(12000.0, sample_rate * 0.48), band_bins + 1)
    bar_matrix = np.zeros((frame_count, band_bins), dtype=np.float32)
    for b_idx in range(band_bins):
        mask = (freqs >= edges[b_idx]) & (freqs < edges[b_idx + 1])
        if np.any(mask):
            bar_matrix[:, b_idx] = spectrum[:, mask].mean(axis=1)
        else:
            nearest = int(np.argmin(np.abs(freqs - edges[b_idx])))
            bar_matrix[:, b_idx] = spectrum[:, nearest]
    bar_peak = float(np.percentile(bar_matrix, 99.0))
    if bar_peak > 1e-7:
        bar_matrix = np.clip(bar_matrix / bar_peak, 0.0, 1.0).astype(np.float32)
    else:
        bar_matrix.fill(0.0)

    return AudioFeatures(
        fps=safe_fps,
        frame_count=frame_count,
        sub_bass=apply_attack_release(_normalize_array(raw_sub), attack, release),
        bass=apply_attack_release(_normalize_array(raw_bass), attack, release),
        mid=apply_attack_release(_normalize_array(raw_mid), attack, release),
        high=apply_attack_release(_normalize_array(raw_high), attack, release),
        rms=apply_attack_release(_normalize_array(raw_rms), attack, release),
        onset_pulse=apply_attack_release(_normalize_array(raw_onset), attack=0.85, release=0.22),
        spectrum_bands=bar_matrix,
    )


def extract_audio_features(
    audio_path: Path,
    fps: float,
    attack: float = 0.65,
    release: float = 0.18,
) -> AudioFeatures:
    """Load an audio file and extract normalized per-frame FFT/STFT features."""
    samples = _load_wav_mono_float32(audio_path, target_sr=TARGET_SAMPLE_RATE)
    return extract_features_from_samples(
        samples=samples,
        fps=fps,
        sample_rate=TARGET_SAMPLE_RATE,
        attack=attack,
        release=release,
    )


def sample_timer_lfo(
    time_sec: float,
    frequency_hz: float = 1.0,
    waveform: WaveformType = "sine",
    phase_offset: float = 0.0,
) -> float:
    """Return a deterministic LFO control value in [0.0, 1.0] for static timer mode."""
    phase = ((float(time_sec) * max(0.01, float(frequency_hz))) + float(phase_offset)) % 1.0
    if waveform == "sine":
        return float(0.5 + 0.5 * np.sin(2.0 * np.pi * phase))
    if waveform == "triangle":
        return float(1.0 - abs(2.0 * phase - 1.0))
    if waveform == "square":
        return 1.0 if phase < 0.5 else 0.0
    # sawtooth
    return float(phase)
