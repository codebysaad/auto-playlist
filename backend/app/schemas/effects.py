"""Pydantic v2 DTO schemas for Effect Presets, Composite Stacks, Plugins, and Overlays."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

TriggerMode = Literal["audio_reactive", "timer"]
BlendMode = Literal["normal", "screen", "add", "multiply", "overlay"]


class EffectParamSchemaItem(BaseModel):
    """Schema descriptor for auto-generating dynamic Effect Studio parameter controls."""

    name: str
    label: str
    type: Literal["float", "int", "bool", "color", "select"]
    default: Any
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: list[str] = Field(default_factory=list)


class EffectPresetResponse(BaseModel):
    """Serialized built-in or user-saved effect preset."""

    id: str
    name: str
    effect_type: str
    is_builtin: bool
    trigger_mode: TriggerMode
    params: dict[str, Any] = Field(default_factory=dict)
    param_schema: list[EffectParamSchemaItem] = Field(default_factory=list)
    created_at: datetime


class EffectPresetCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    effect_type: str = Field(..., min_length=1, max_length=128)
    trigger_mode: TriggerMode = "audio_reactive"
    params: dict[str, Any] = Field(default_factory=dict)


class EffectPresetUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    trigger_mode: TriggerMode | None = None
    params: dict[str, Any] | None = None


class EffectStackLayerItem(BaseModel):
    preset_id: str
    enabled: bool = True
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    blend_mode: BlendMode = "normal"
    trigger_mode_override: TriggerMode | None = None
    params_override: dict[str, Any] = Field(default_factory=dict)
    lfo_hz: float = Field(default=1.0, ge=0.05, le=10.0)


class EffectStackResponse(BaseModel):
    id: str
    name: str
    layers: list[EffectStackLayerItem] = Field(default_factory=list)
    created_at: datetime


class EffectStackCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    layers: list[EffectStackLayerItem] = Field(default_factory=list)


class EffectStackUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    layers: list[EffectStackLayerItem] | None = None


class PluginReloadResponse(BaseModel):
    loaded_plugin_ids: list[str] = Field(default_factory=list)
    errors: list[dict[str, str]] = Field(default_factory=list)
    total_available_effects: int = 0


class OverlayAssetResponse(BaseModel):
    file_name: str
    file_path: str
    size_bytes: int
