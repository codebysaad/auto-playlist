"""Built-in geometric, chromatic, and CRT vectorized visual effects (5 of 10)."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from app.effects.base import BaseEffect, EffectParamSpec, FrameContext


class DjBassBounceEffect(BaseEffect):
    effect_id = "dj_bass_bounce"
    display_name = "DJ Bass Bounce (Naik-Turun)"
    description = "Zoom-in/out dinamis + dorongan vertikal mengikuti bass atau timer LFO."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("intensity", "Intensity", "float", 0.7, 0.0, 1.5, 0.05),
            EffectParamSpec("max_zoom", "Max Zoom", "float", 0.08, 0.0, 0.25, 0.01),
            EffectParamSpec("bounce_px", "Vertical Bounce (px)", "int", 14, 0, 60, 1),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        intensity = float(params.get("intensity", 0.7))
        max_zoom = float(params.get("max_zoom", 0.08))
        bounce_px = float(params.get("bounce_px", 14))
        sig = float(np.clip(ctx.signal * intensity, 0.0, 1.5))

        h, w = frame.shape[:2]
        zoom = 1.0 + (sig * max_zoom)
        tx = 0.0
        ty = -sig * bounce_px
        # Add subtle edge padding via slightly larger crop scale so bounce never exposes black border.
        safe_zoom = max(zoom, 1.0 + (abs(ty) * 2.2 / max(1, h)))
        mat = np.array(
            [
                [safe_zoom, 0.0, (w * (1.0 - safe_zoom)) * 0.5 + tx],
                [0.0, safe_zoom, (h * (1.0 - safe_zoom)) * 0.5 + ty],
            ],
            dtype=np.float32,
        )
        return cv2.warpAffine(
            frame, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101
        )


class BeatShakeEffect(BaseEffect):
    effect_id = "beat_shake"
    display_name = "Camera Beat Shake"
    description = "Getaran kamera mikro horizontal/vertikal saat beat kuat."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("amplitude_px", "Amplitude (px)", "int", 10, 1, 40, 1),
            EffectParamSpec("axis", "Axis", "select", "both", options=("both", "horizontal", "vertical")),
            EffectParamSpec("threshold", "Threshold", "float", 0.35, 0.0, 0.95, 0.05),
            EffectParamSpec("edge_zoom_comp", "Edge Zoom Compensation", "float", 1.04, 1.0, 1.15, 0.01),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        threshold = float(params.get("threshold", 0.35))
        sig = ctx.onset_pulse if ctx.trigger_mode == "audio_reactive" else ctx.signal
        if sig < threshold:
            return frame
        amp = float(params.get("amplitude_px", 10)) * ((sig - threshold) / max(0.05, 1.0 - threshold))
        axis = str(params.get("axis", "both"))
        zoom = float(params.get("edge_zoom_comp", 1.04))

        phase = ctx.frame_index * 2.39996
        dx = float(np.sin(phase) * amp) if axis in ("both", "horizontal") else 0.0
        dy = float(np.cos(phase * 1.37) * amp) if axis in ("both", "vertical") else 0.0

        h, w = frame.shape[:2]
        mat = np.array(
            [
                [zoom, 0.0, (w * (1.0 - zoom)) * 0.5 + dx],
                [0.0, zoom, (h * (1.0 - zoom)) * 0.5 + dy],
            ],
            dtype=np.float32,
        )
        return cv2.warpAffine(
            frame, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101
        )


class ChromaticGlitchEffect(BaseEffect):
    effect_id = "chromatic_glitch"
    display_name = "Chromatic Aberration Pulse"
    description = "Pemisahan kanal RGB dinamis saat puncak beat/timer."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("max_shift_px", "Max Shift (px)", "int", 10, 1, 40, 1),
            EffectParamSpec("direction", "Direction", "select", "horizontal", options=("horizontal", "vertical", "diagonal")),
            EffectParamSpec("threshold", "Threshold", "float", 0.25, 0.0, 0.95, 0.05),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        threshold = float(params.get("threshold", 0.25))
        if ctx.signal < threshold:
            return frame
        strength = (ctx.signal - threshold) / max(0.05, 1.0 - threshold)
        shift = int(round(float(params.get("max_shift_px", 10)) * strength))
        if shift <= 0:
            return frame
        direction = str(params.get("direction", "horizontal"))

        out = frame.copy()
        if direction == "horizontal":
            out[:, :, 2] = np.roll(frame[:, :, 2], shift, axis=1)   # R right
            out[:, :, 0] = np.roll(frame[:, :, 0], -shift, axis=1)  # B left
        elif direction == "vertical":
            out[:, :, 2] = np.roll(frame[:, :, 2], shift, axis=0)
            out[:, :, 0] = np.roll(frame[:, :, 0], -shift, axis=0)
        else:
            out[:, :, 2] = np.roll(frame[:, :, 2], (shift, shift), axis=(0, 1))
            out[:, :, 0] = np.roll(frame[:, :, 0], (-shift, -shift), axis=(0, 1))
        return out


class ColorShiftWaveEffect(BaseEffect):
    effect_id = "color_shift_wave"
    display_name = "Hue & Saturation Pulse"
    description = "Pergeseran hue, saturasi, atau kontras halus mengikuti mid/high atau timer."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("hue_range", "Hue Range", "int", 22, 0, 90, 1),
            EffectParamSpec("sat_boost", "Saturation Boost", "float", 0.35, 0.0, 1.0, 0.05),
            EffectParamSpec("cycle_speed", "Cycle Speed", "float", 0.5, 0.0, 4.0, 0.1),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        hue_range = float(params.get("hue_range", 22))
        sat_boost = float(params.get("sat_boost", 0.35))
        cycle_speed = float(params.get("cycle_speed", 0.5))

        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
        wave = float(np.sin(ctx.time_sec * cycle_speed * 2.0 * np.pi))
        hue_delta = wave * hue_range * (0.3 + 0.7 * ctx.signal)
        hsv[:, :, 0] = (hsv[:, :, 0] + hue_delta) % 180.0
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (1.0 + sat_boost * ctx.signal), 0.0, 255.0)
        return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


class RetroScanlinePulseEffect(BaseEffect):
    effect_id = "retro_scanline_pulse"
    display_name = "Retro CRT & Scanline Glow"
    description = "Garis scanline + bloom lembut yang berdenyut ritmis."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("line_spacing", "Line Spacing (px)", "int", 4, 2, 12, 1),
            EffectParamSpec("scanline_opacity", "Scanline Opacity", "float", 0.25, 0.0, 0.75, 0.05),
            EffectParamSpec("bloom_strength", "Bloom Strength", "float", 0.3, 0.0, 1.0, 0.05),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        spacing = max(2, int(params.get("line_spacing", 4)))
        scan_opacity = float(np.clip(params.get("scanline_opacity", 0.25), 0.0, 0.85))
        bloom = float(np.clip(params.get("bloom_strength", 0.3), 0.0, 1.0)) * (0.5 + 0.5 * ctx.signal)

        out = frame.astype(np.float32)
        if bloom > 0.01:
            blurred = cv2.GaussianBlur(frame, (0, 0), sigmaX=7.0, sigmaY=7.0).astype(np.float32)
            out = out + (blurred * bloom * 0.65)

        h = frame.shape[0]
        mask = np.ones((h, 1, 1), dtype=np.float32)
        mask[::spacing, :, :] = 1.0 - scan_opacity
        out *= mask
        return np.clip(out, 0.0, 255.0).astype(np.uint8)
