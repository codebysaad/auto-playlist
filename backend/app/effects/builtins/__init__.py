"""Registry exposing all 10 built-in vectorized visual effects."""

from __future__ import annotations

from app.effects.base import BaseEffect
from app.effects.builtins.motion_effects import (
    BeatShakeEffect,
    ChromaticGlitchEffect,
    ColorShiftWaveEffect,
    DjBassBounceEffect,
    RetroScanlinePulseEffect,
)
from app.effects.builtins.overlay_effects import (
    FloatingParticlesEffect,
    NeonVignetteEffect,
    RadialVisualizerEffect,
    SpectrumBarsEffect,
    StrobeFlashEffect,
)

BUILTIN_EFFECT_CLASSES: tuple[type[BaseEffect], ...] = (
    DjBassBounceEffect,
    StrobeFlashEffect,
    SpectrumBarsEffect,
    RadialVisualizerEffect,
    BeatShakeEffect,
    ChromaticGlitchEffect,
    NeonVignetteEffect,
    FloatingParticlesEffect,
    ColorShiftWaveEffect,
    RetroScanlinePulseEffect,
)

BUILTIN_EFFECT_MAP: dict[str, type[BaseEffect]] = {
    cls.effect_id: cls for cls in BUILTIN_EFFECT_CLASSES
}
