/**
 * TypeScript DTO contracts for Effects, Presets, Composite Stacks, Plugins, and Overlays.
 */

export type TriggerMode = "audio_reactive" | "timer";
export type BlendMode = "normal" | "screen" | "add" | "multiply" | "overlay";

export interface EffectParamSchemaItem {
  name: string;
  label: string;
  type: "float" | "int" | "bool" | "color" | "select";
  default: string | number | boolean;
  min: number | null;
  max: number | null;
  step: number | null;
  options: string[];
}

export interface EffectPresetResponse {
  id: string;
  name: string;
  effect_type: string;
  is_builtin: boolean;
  trigger_mode: TriggerMode;
  params: Record<string, string | number | boolean>;
  param_schema: EffectParamSchemaItem[];
  created_at: string;
}

export interface EffectStackLayerItem {
  preset_id: string;
  enabled: boolean;
  opacity: number;
  blend_mode: BlendMode;
  trigger_mode_override: TriggerMode | null;
  params_override: Record<string, string | number | boolean>;
  lfo_hz: number;
}

export interface EffectStackResponse {
  id: string;
  name: string;
  layers: EffectStackLayerItem[];
  created_at: string;
}

export interface PluginReloadResponse {
  loaded_plugin_ids: string[];
  errors: Array<{ file: string; error: string }>;
  total_available_effects: number;
}

export interface OverlayAssetResponse {
  file_name: string;
  file_path: string;
  size_bytes: number;
}
