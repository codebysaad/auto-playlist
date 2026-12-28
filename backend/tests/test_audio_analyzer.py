"""Unit tests for Task T6.1 (STFT/FFT Audio Feature Extractor & Timer LFO)."""

from __future__ import annotations

import numpy as np
import pytest

from app.core.audio_analyzer import (
    TARGET_SAMPLE_RATE,
    apply_attack_release,
    extract_features_from_samples,
    sample_timer_lfo,
)


def test_fft_feature_extractor_normalized_bounds_and_band_selectivity() -> None:
    duration_sec = 2.0
    t = np.linspace(0.0, duration_sec, int(TARGET_SAMPLE_RATE * duration_sec), endpoint=False, dtype=np.float32)

    # Pure 100 Hz sine wave should concentrate energy in the `bass` band (60-250 Hz).
    bass_wave = 0.8 * np.sin(2.0 * np.pi * 100.0 * t)
    feats = extract_features_from_samples(bass_wave, fps=30.0)

    assert feats.frame_count == 60
    assert feats.spectrum_bands.shape == (60, 32)
    for name in ("sub_bass", "bass", "mid", "high", "rms", "onset_pulse"):
        arr = getattr(feats, name)
        assert arr.shape == (60,)
        assert float(arr.min()) >= 0.0
        assert float(arr.max()) <= 1.0

    assert float(feats.bass.mean()) > float(feats.high.mean())


def test_attack_release_and_timer_lfo() -> None:
    step = np.array([0.0, 0.0, 1.0, 1.0, 0.0, 0.0], dtype=np.float32)
    env = apply_attack_release(step, attack=0.7, release=0.2)
    assert env[2] == pytest.approx(0.7, abs=1e-4)
    assert env[3] > env[2]
    assert env[4] < env[3]
    assert env[4] > 0.0

    for wf in ("sine", "triangle", "square", "sawtooth"):
        vals = [sample_timer_lfo(x, frequency_hz=1.0, waveform=wf) for x in (0.0, 0.25, 0.5, 0.75)]  # type: ignore[arg-type]
        assert all(0.0 <= v <= 1.0 for v in vals)
