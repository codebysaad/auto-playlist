"""Vectorized frame compositor applying Blend Modes, Effect Stacks, Overlays, and Ken Burns."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from app.core.audio_analyzer import AudioFeatures, sample_timer_lfo
from app.core.visual_planner import smoothstep
from app.effects.base import BaseEffect, BlendMode, FrameContext, TriggerMode
from app.effects.plugin_loader import get_effect_class

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CompiledEffectLayer:
    """Resolved layer ready for fast per-frame execution inside the render loop."""

    effect_id: str
    effect: BaseEffect
    enabled: bool = True
    opacity: float = 1.0
    blend_mode: BlendMode = "normal"
    trigger_mode: TriggerMode = "audio_reactive"
    params: dict[str, Any] = field(default_factory=dict)
    signal_band: str = "bass"
    lfo_hz: float = 1.0
    lfo_waveform: str = "sine"


def blend_frames(
    base: np.ndarray,
    layer: np.ndarray,
    blend_mode: BlendMode = "normal",
    opacity: float = 1.0,
) -> np.ndarray:
    """Blend two BGR uint8 frames of equal shape using vectorized float32 math."""
    op = float(np.clip(opacity, 0.0, 1.0))
    if op <= 0.001:
        return base
    if blend_mode == "normal" and op >= 0.999:
        return layer

    a = base.astype(np.float32) / 255.0
    b = layer.astype(np.float32) / 255.0

    if blend_mode == "normal":
        blended = b
    elif blend_mode == "screen":
        blended = 1.0 - (1.0 - a) * (1.0 - b)
    elif blend_mode == "add":
        blended = np.minimum(1.0, a + b)
    elif blend_mode == "multiply":
        blended = a * b
    else:  # overlay
        blended = np.where(a < 0.5, 2.0 * a * b, 1.0 - 2.0 * (1.0 - a) * (1.0 - b))

    out = a * (1.0 - op) + blended * op
    return np.clip(out * 255.0, 0.0, 255.0).astype(np.uint8)


def apply_rgba_overlay(
    base_bgr: np.ndarray,
    overlay_bgra: np.ndarray,
    opacity: float = 1.0,
) -> np.ndarray:
    """Composite a BGRA PNG/overlay frame onto a BGR base frame respecting alpha channel."""
    if overlay_bgra.ndim != 3 or overlay_bgra.shape[2] != 4:
        return base_bgr
    h, w = base_bgr.shape[:2]
    if overlay_bgra.shape[:2] != (h, w):
        overlay_bgra = cv2.resize(overlay_bgra, (w, h), interpolation=cv2.INTER_LINEAR)
    alpha = (overlay_bgra[:, :, 3:4].astype(np.float32) / 255.0) * float(np.clip(opacity, 0.0, 1.0))
    fg = overlay_bgra[:, :, :3].astype(np.float32)
    bg = base_bgr.astype(np.float32)
    return np.clip(bg * (1.0 - alpha) + fg * alpha, 0.0, 255.0).astype(np.uint8)


def apply_ken_burns_frame(
    image_bgr: np.ndarray,
    progress_0_to_1: float,
    out_w: int,
    out_h: int,
    zoom_in: bool = True,
    max_zoom: float = 1.08,
) -> np.ndarray:
    """Apply smoothstep Ken Burns zoom & subtle pan to a pre-sized image frame."""
    t = smoothstep(progress_0_to_1)
    if not zoom_in:
        t = 1.0 - t
    zoom = 1.0 + (max_zoom - 1.0) * t
    pan_x = (t - 0.5) * out_w * 0.025
    pan_y = (0.5 - t) * out_h * 0.015
    mat = np.array(
        [
            [zoom, 0.0, (out_w * (1.0 - zoom)) * 0.5 + pan_x],
            [0.0, zoom, (out_h * (1.0 - zoom)) * 0.5 + pan_y],
        ],
        dtype=np.float32,
    )
    return cv2.warpAffine(
        image_bgr, mat, (out_w, out_h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101
    )


def compile_layers_from_dicts(
    layer_specs: Sequence[dict[str, Any]],
) -> list[CompiledEffectLayer]:
    """Instantiate enabled effect layers from database stack layer JSON dictionaries."""
    compiled: list[CompiledEffectLayer] = []
    for raw in layer_specs:
        if not raw.get("enabled", True):
            continue
        effect_id = str(raw.get("effect_type", "")).strip()
        cls = get_effect_class(effect_id)
        if cls is None:
            logger.warning("Effect class '%s' not found; skipping layer.", effect_id)
            continue
        defaults = cls.get_default_params()
        merged_params = {**defaults, **(raw.get("params") or {})}
        trigger: TriggerMode = "timer" if raw.get("trigger_mode") == "timer" else "audio_reactive"
        raw_blend = str(raw.get("blend_mode", "normal"))
        blend: BlendMode = (
            raw_blend  # type: ignore[assignment]
            if raw_blend in ("normal", "screen", "add", "multiply", "overlay")
            else "normal"
        )
        compiled.append(
            CompiledEffectLayer(
                effect_id=effect_id,
                effect=cls(),
                enabled=True,
                opacity=float(np.clip(raw.get("opacity", 1.0), 0.0, 1.0)),
                blend_mode=blend,
                trigger_mode=trigger,
                params=merged_params,
                signal_band=str(raw.get("signal_band", "bass")),
                lfo_hz=float(raw.get("lfo_hz", 1.0)),
                lfo_waveform=str(raw.get("lfo_waveform", "sine")),
            )
        )
    return compiled


class FrameCompositor:
    """Executes an ordered stack of vectorized effects safely across video frames."""

    def __init__(self, layers: Sequence[CompiledEffectLayer]) -> None:
        self._layers = [layer for layer in layers if layer.enabled]

    @property
    def is_empty(self) -> bool:
        return len(self._layers) == 0

    def process_frame(
        self,
        frame_bgr: np.ndarray,
        frame_index: int,
        fps: float,
        audio_features: AudioFeatures | None = None,
    ) -> np.ndarray:
        """Apply every enabled layer sequentially with plugin error isolation."""
        if not self._layers:
            return frame_bgr

        current = frame_bgr
        h, w = current.shape[:2]
        time_sec = float(frame_index) / max(1.0, float(fps))

        sub_bass = bass = mid = high = rms = onset = 0.0
        bands = np.zeros(32, dtype=np.float32)
        if audio_features is not None and audio_features.frame_count > 0:
            idx = min(max(0, frame_index), audio_features.frame_count - 1)
            sub_bass = float(audio_features.sub_bass[idx])
            bass = float(audio_features.bass[idx])
            mid = float(audio_features.mid[idx])
            high = float(audio_features.high[idx])
            rms = float(audio_features.rms[idx])
            onset = float(audio_features.onset_pulse[idx])
            bands = audio_features.spectrum_bands[idx]

        for layer in self._layers:
            if layer.trigger_mode == "timer":
                wf = layer.lfo_waveform if layer.lfo_waveform in ("sine", "triangle", "square", "sawtooth") else "sine"
                sig = sample_timer_lfo(time_sec, frequency_hz=layer.lfo_hz, waveform=wf)  # type: ignore[arg-type]
            else:
                sig = (
                    audio_features.signal_for_frame(frame_index, layer.signal_band)
                    if audio_features is not None
                    else 0.0
                )

            ctx = FrameContext(
                frame_index=frame_index,
                time_sec=time_sec,
                fps=fps,
                width=w,
                height=h,
                trigger_mode=layer.trigger_mode,
                signal=sig,
                sub_bass=sub_bass,
                bass=bass,
                mid=mid,
                high=high,
                rms=rms,
                onset_pulse=onset,
                spectrum_bands=bands,
            )

            try:
                candidate = layer.effect.apply(current, ctx, layer.params)
                if (
                    isinstance(candidate, np.ndarray)
                    and candidate.shape == current.shape
                    and candidate.dtype == np.uint8
                ):
                    current = blend_frames(current, candidate, layer.blend_mode, layer.opacity)
            except Exception as exc:
                logger.warning("Effect '%s' raised an error on frame %d: %s", layer.effect_id, frame_index, exc)
                continue

        return current
