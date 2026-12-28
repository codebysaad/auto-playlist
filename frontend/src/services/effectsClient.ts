import { apiRequest } from "./apiClient";
import type {
  EffectPresetResponse,
  EffectStackLayerItem,
  EffectStackResponse,
  OverlayAssetResponse,
  PluginReloadResponse,
  TriggerMode,
} from "../types/effects";

export async function listEffectPresets(signal?: AbortSignal): Promise<EffectPresetResponse[]> {
  return apiRequest<EffectPresetResponse[]>("/api/v1/effects/presets", { method: "GET", signal });
}

export async function createEffectPreset(payload: {
  name: string;
  effect_type: string;
  trigger_mode: TriggerMode;
  params: Record<string, string | number | boolean>;
}): Promise<EffectPresetResponse> {
  return apiRequest<EffectPresetResponse>("/api/v1/effects/presets", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function deleteEffectPreset(presetId: string): Promise<void> {
  await apiRequest<{ id: string; deleted: boolean }>(
    `/api/v1/effects/presets/${encodeURIComponent(presetId)}`,
    { method: "DELETE" },
  );
}

export async function listEffectStacks(signal?: AbortSignal): Promise<EffectStackResponse[]> {
  return apiRequest<EffectStackResponse[]>("/api/v1/effects/stacks", { method: "GET", signal });
}

export async function createEffectStack(payload: {
  name: string;
  layers: EffectStackLayerItem[];
}): Promise<EffectStackResponse> {
  return apiRequest<EffectStackResponse>("/api/v1/effects/stacks", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateEffectStack(
  stackId: string,
  payload: { name?: string; layers?: EffectStackLayerItem[] },
): Promise<EffectStackResponse> {
  return apiRequest<EffectStackResponse>(
    `/api/v1/effects/stacks/${encodeURIComponent(stackId)}`,
    { method: "PATCH", body: JSON.stringify(payload) },
  );
}

export async function deleteEffectStack(stackId: string): Promise<void> {
  await apiRequest<{ id: string; deleted: boolean }>(
    `/api/v1/effects/stacks/${encodeURIComponent(stackId)}`,
    { method: "DELETE" },
  );
}

export async function reloadEffectPlugins(): Promise<PluginReloadResponse> {
  return apiRequest<PluginReloadResponse>("/api/v1/effects/plugins/reload", { method: "POST" });
}

export async function listOverlayAssets(signal?: AbortSignal): Promise<OverlayAssetResponse[]> {
  return apiRequest<OverlayAssetResponse[]>("/api/v1/effects/overlays", { method: "GET", signal });
}

export async function uploadOverlayAsset(file: File): Promise<OverlayAssetResponse> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<OverlayAssetResponse>("/api/v1/effects/overlays/upload", {
    method: "POST",
    body: form,
  });
}
