"""Abstract BaseEffect contract and parameter schema definitions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

ParamType = Literal["float", "int", "bool", "color", "select"]
TriggerMode = Literal["audio_reactive", "timer"]
BlendMode = Literal["normal", "screen", "add", "multiply", "overlay"]


@dataclass(frozen=True, slots=True)
class EffectParamSpec:
    """Declarative parameter definition used by backend validation and dynamic UI forms."""

    name: str
    label: str
    type: ParamType
    default: Any
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "type": self.type,
            "default": self.default,
            "min": self.min,
            "max": self.max,
            "step": self.step,
            "options": list(self.options),
        }


@dataclass(slots=True)
class FrameContext:
    """Per-frame timing and audio/timer control signals passed to ``BaseEffect.apply``."""

    frame_index: int
    time_sec: float
    fps: float
    width: int
    height: int
    trigger_mode: TriggerMode
    signal: float  # Primary [0.0, 1.0] control signal (audio band or timer LFO)
    sub_bass: float = 0.0
    bass: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    rms: float = 0.0
    onset_pulse: float = 0.0
    spectrum_bands: np.ndarray = field(
        default_factory=lambda: np.zeros(32, dtype=np.float32)
    )


def hex_to_bgr(color_hex: str, fallback: tuple[int, int, int] = (255, 255, 255)) -> tuple[int, int, int]:
    """Parse ``#RRGGBB`` hex color string into OpenCV BGR uint8 tuple."""
    cleaned = color_hex.strip().lstrip("#")
    if len(cleaned) != 6:
        return fallback
    try:
        r = int(cleaned[0:2], 16)
        g = int(cleaned[2:4], 16)
        b = int(cleaned[4:6], 16)
        return (b, g, r)
    except ValueError:
        return fallback


class BaseEffect(ABC):
    """Base contract for every built-in effect and custom plugin in ``plugins/``."""

    effect_id: str = ""
    display_name: str = ""
    description: str = ""
    supports_audio_reactive: bool = True
    supports_timer: bool = True
    is_builtin: bool = False

    @classmethod
    def get_param_schema(cls) -> list[EffectParamSpec]:
        """Return declarative parameter schema used to auto-generate the Effect Studio UI."""
        return []

    @classmethod
    def get_default_params(cls) -> dict[str, Any]:
        """Build default parameter dict directly from ``get_param_schema()``."""
        return {spec.name: spec.default for spec in cls.get_param_schema()}

    @abstractmethod
    def apply(
        self,
        frame: np.ndarray,
        ctx: FrameContext,
        params: dict[str, Any],
    ) -> np.ndarray:
        """Transform a BGR uint8 ``(H, W, 3)`` frame using vectorized NumPy/OpenCV ops."""
