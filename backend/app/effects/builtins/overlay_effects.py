"""Built-in strobe, equalizer, radial ring, vignette, and bokeh effects (5 of 10)."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from app.effects.base import BaseEffect, EffectParamSpec, FrameContext, hex_to_bgr


class StrobeFlashEffect(BaseEffect):
    effect_id = "strobe_flash"
    display_name = "Kelap-Kelip / Strobe Flash"
    description = "Kilatan kecerahan/warna ritmis pada puncak onset atau interval timer."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("flash_color", "Flash Color", "color", "#FFFFFF"),
            EffectParamSpec("threshold", "Threshold", "float", 0.45, 0.0, 0.95, 0.05),
            EffectParamSpec("max_opacity", "Max Opacity", "float", 0.55, 0.05, 1.0, 0.05),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        threshold = float(params.get("threshold", 0.45))
        max_op = float(np.clip(params.get("max_opacity", 0.55), 0.0, 1.0))
        sig = ctx.onset_pulse if ctx.trigger_mode == "audio_reactive" else ctx.signal
        if sig < threshold:
            return frame
        alpha = ((sig - threshold) / max(0.05, 1.0 - threshold)) * max_op
        bgr = np.array(hex_to_bgr(str(params.get("flash_color", "#FFFFFF"))), dtype=np.float32)
        out = frame.astype(np.float32) * (1.0 - alpha) + bgr * alpha
        return np.clip(out, 0.0, 255.0).astype(np.uint8)


class SpectrumBarsEffect(BaseEffect):
    effect_id = "spectrum_bars"
    display_name = "Equalizer Spectrum Bars"
    description = "Bar vertikal 16–64 band ala DJ di bawah/atas/tengah layar."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("bar_count", "Bar Count", "int", 32, 16, 64, 4),
            EffectParamSpec("color_start", "Color Start", "color", "#10B981"),
            EffectParamSpec("color_end", "Color End", "color", "#38BDF8"),
            EffectParamSpec("position", "Position", "select", "bottom", options=("bottom", "top", "center")),
            EffectParamSpec("mirror", "Mirror", "bool", True),
            EffectParamSpec("bar_height", "Max Bar Height (%)", "float", 0.28, 0.08, 0.6, 0.02),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        out = frame.copy()
        h, w = out.shape[:2]
        bar_count = max(8, min(64, int(params.get("bar_count", 32))))
        pos = str(params.get("position", "bottom"))
        mirror = bool(params.get("mirror", True))
        max_h = int(h * float(np.clip(params.get("bar_height", 0.28), 0.05, 0.7)))

        src = ctx.spectrum_bands
        if ctx.trigger_mode == "timer" or src.size == 0:
            x_t = np.linspace(0.0, np.pi * 2.0, bar_count, dtype=np.float32)
            vals = (0.35 + 0.65 * (0.5 + 0.5 * np.sin(x_t + ctx.time_sec * 4.0))) * max(0.25, ctx.signal)
        else:
            vals = np.interp(
                np.linspace(0.0, 1.0, bar_count),
                np.linspace(0.0, 1.0, src.size),
                src,
            ).astype(np.float32)

        if mirror:
            half = bar_count // 2
            left = vals[:half][::-1]
            vals = np.concatenate([left, vals[: bar_count - half]])

        c1 = np.array(hex_to_bgr(str(params.get("color_start", "#10B981"))), dtype=np.float32)
        c2 = np.array(hex_to_bgr(str(params.get("color_end", "#38BDF8"))), dtype=np.float32)
        margin_x = int(w * 0.08)
        usable_w = max(1, w - 2 * margin_x)
        slot_w = usable_w / bar_count
        bar_w = max(2, int(slot_w * 0.72))

        for i in range(bar_count):
            t = i / max(1, bar_count - 1)
            color = tuple(int(v) for v in (c1 * (1.0 - t) + c2 * t))
            bh = max(4, int(float(vals[i]) * max_h))
            x1 = int(margin_x + i * slot_w)
            x2 = min(w - 1, x1 + bar_w)
            if pos == "top":
                y1, y2 = int(h * 0.06), int(h * 0.06) + bh
            elif pos == "center":
                cy = h // 2
                y1, y2 = cy - bh // 2, cy + bh // 2
            else:
                y2 = int(h * 0.94)
                y1 = y2 - bh
            cv2.rectangle(out, (x1, y1), (x2, y2), color, thickness=-1)
        return out


class RadialVisualizerEffect(BaseEffect):
    effect_id = "radial_visualizer"
    display_name = "Circular Audio Ring"
    description = "Cincin spektrum melingkar di pusat layar."
    is_builtin = True

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("radius", "Base Radius (px)", "int", 140, 40, 400, 10),
            EffectParamSpec("line_thickness", "Line Thickness", "int", 3, 1, 10, 1),
            EffectParamSpec("color", "Ring Color", "color", "#38BDF8"),
            EffectParamSpec("rotation_speed", "Rotation Speed", "float", 0.4, 0.0, 3.0, 0.1),
            EffectParamSpec("sensitivity", "Sensitivity", "float", 1.0, 0.2, 2.5, 0.1),
        ]

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        out = frame.copy()
        h, w = out.shape[:2]
        cx, cy = w // 2, h // 2
        scale = min(w, h) / 720.0
        base_r = max(20.0, float(params.get("radius", 140)) * scale * (1.0 + 0.12 * ctx.signal))
        thickness = max(1, int(params.get("line_thickness", 3)))
        color = hex_to_bgr(str(params.get("color", "#38BDF8")))
        rot = ctx.time_sec * float(params.get("rotation_speed", 0.4))
        sens = float(params.get("sensitivity", 1.0))

        spokes = 48
        src = ctx.spectrum_bands
        if ctx.trigger_mode == "timer" or src.size == 0:
            vals = np.full(spokes, max(0.15, ctx.signal), dtype=np.float32)
        else:
            vals = np.interp(np.linspace(0, 1, spokes), np.linspace(0, 1, src.size), src)

        angles = np.linspace(0.0, 2.0 * np.pi, spokes, endpoint=False) + rot
        max_len = min(w, h) * 0.16 * sens
        r_out = base_r + (vals * max_len)
        x1 = np.rint(cx + np.cos(angles) * base_r).astype(np.int32)
        y1 = np.rint(cy + np.sin(angles) * base_r).astype(np.int32)
        x2 = np.rint(cx + np.cos(angles) * r_out).astype(np.int32)
        y2 = np.rint(cy + np.sin(angles) * r_out).astype(np.int32)

        cv2.circle(out, (cx, cy), int(base_r), color, thickness=thickness, lineType=cv2.LINE_AA)
        for i in range(spokes):
            cv2.line(
                out, (int(x1[i]), int(y1[i])), (int(x2[i]), int(y2[i])), color, thickness, cv2.LINE_AA
            )
        return out


class NeonVignetteEffect(BaseEffect):
    effect_id = "neon_vignette"
    display_name = "Neon Pulse Vignette"
    description = "Bingkai cahaya neon/vignette berpendar di tepi layar."
    is_builtin = True

    def __init__(self) -> None:
        self._mask_cache: dict[tuple[int, int, float], np.ndarray] = {}

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("glow_color", "Glow Color", "color", "#10B981"),
            EffectParamSpec("spread", "Spread", "float", 0.65, 0.2, 1.2, 0.05),
            EffectParamSpec("min_alpha", "Min Alpha", "float", 0.1, 0.0, 0.8, 0.05),
            EffectParamSpec("max_alpha", "Max Alpha", "float", 0.6, 0.05, 1.0, 0.05),
        ]

    def _get_radial_mask(self, h: int, w: int, spread: float) -> np.ndarray:
        key = (h, w, round(spread, 2))
        cached = self._mask_cache.get(key)
        if cached is not None:
            return cached
        ys = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        xs = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
        dist = np.sqrt(xs * xs + ys * ys) / np.sqrt(2.0)
        mask = np.clip((dist - (1.0 - spread)) / max(0.05, spread), 0.0, 1.0) ** 2
        mask = mask[:, :, None].astype(np.float32)
        self._mask_cache[key] = mask
        return mask

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        h, w = frame.shape[:2]
        spread = float(np.clip(params.get("spread", 0.65), 0.15, 1.2))
        min_a = float(np.clip(params.get("min_alpha", 0.1), 0.0, 1.0))
        max_a = float(np.clip(params.get("max_alpha", 0.6), min_a, 1.0))
        alpha = (min_a + (max_a - min_a) * ctx.signal) * self._get_radial_mask(h, w, spread)
        color = np.array(hex_to_bgr(str(params.get("glow_color", "#10B981"))), dtype=np.float32)
        out = frame.astype(np.float32) * (1.0 - alpha) + color * alpha
        return np.clip(out, 0.0, 255.0).astype(np.uint8)


class FloatingParticlesEffect(BaseEffect):
    effect_id = "floating_particles"
    display_name = "Audio Bokeh / Particles"
    description = "Partikel cahaya melayang yang ukuran & kecerahannya berdenyut mengikuti musik."
    is_builtin = True

    def __init__(self) -> None:
        self._particle_cache: dict[tuple[int, int], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        return [
            EffectParamSpec("particle_count", "Particle Count", "int", 28, 8, 80, 4),
            EffectParamSpec("speed", "Float Speed", "float", 0.6, 0.1, 3.0, 0.1),
            EffectParamSpec("max_size_px", "Max Size (px)", "int", 18, 4, 48, 2),
            EffectParamSpec("color", "Particle Color", "color", "#FDE68A"),
            EffectParamSpec("seed", "Seed", "int", 42, 0, 9999, 1),
        ]

    def _get_particles(
        self, count: int, seed: int
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        key = (count, seed)
        cached = self._particle_cache.get(key)
        if cached is not None:
            return cached
        rng = np.random.default_rng(seed)
        pos = rng.random((count, 2), dtype=np.float32)
        vel = np.column_stack(
            [
                rng.uniform(-0.04, 0.04, size=count),
                rng.uniform(-0.12, -0.03, size=count),
            ]
        ).astype(np.float32)
        size_factor = rng.uniform(0.35, 1.0, size=count).astype(np.float32)
        self._particle_cache[key] = (pos, vel, size_factor)
        return pos, vel, size_factor

    def apply(self, frame: np.ndarray, ctx: FrameContext, params: dict[str, Any]) -> np.ndarray:
        h, w = frame.shape[:2]
        count = max(4, min(100, int(params.get("particle_count", 28))))
        seed = int(params.get("seed", 42))
        speed = float(params.get("speed", 0.6))
        max_sz = float(params.get("max_size_px", 18)) * (min(w, h) / 720.0)
        color = hex_to_bgr(str(params.get("color", "#FDE68A")))

        base_pos, vel, size_factor = self._get_particles(count, seed)
        xy = (base_pos + vel * (ctx.time_sec * speed)) % 1.0
        overlay = frame.copy()
        pulse = 0.65 + 0.65 * ctx.signal
        for i in range(count):
            px = int(xy[i, 0] * w)
            py = int(xy[i, 1] * h)
            rad = max(2, int(size_factor[i] * max_sz * pulse))
            cv2.circle(overlay, (px, py), rad, color, thickness=-1, lineType=cv2.LINE_AA)
        alpha = float(np.clip(0.22 + 0.25 * ctx.signal, 0.05, 0.6))
        return cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0.0)
