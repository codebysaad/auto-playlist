import { Layers, Loader2, RefreshCw, Sparkles, Trash2, Upload } from "lucide-react";
import { type ChangeEvent, type JSX, useCallback, useEffect, useState } from "react";
import { EffectStudio } from "../components/EffectStudio";
import { ApiClientError } from "../services/apiClient";
import {
  deleteEffectStack,
  listEffectPresets,
  listEffectStacks,
  listOverlayAssets,
  reloadEffectPlugins,
  uploadOverlayAsset,
} from "../services/effectsClient";
import type {
  EffectPresetResponse,
  EffectStackResponse,
  OverlayAssetResponse,
  PluginReloadResponse,
} from "../types/effects";

export function PresetLibrary(): JSX.Element {
  const [presets, setPresets] = useState<EffectPresetResponse[]>([]);
  const [stacks, setStacks] = useState<EffectStackResponse[]>([]);
  const [overlays, setOverlays] = useState<OverlayAssetResponse[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [reloadingPlugins, setReloadingPlugins] = useState<boolean>(false);
  const [pluginResult, setPluginResult] = useState<PluginReloadResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = useCallback(async (signal?: AbortSignal): Promise<void> => {
    const [p, s, o] = await Promise.all([
      listEffectPresets(signal),
      listEffectStacks(signal),
      listOverlayAssets(signal),
    ]);
    setPresets(p);
    setStacks(s);
    setOverlays(o);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    loadAll(controller.signal)
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorMsg("Gagal memuat pustaka efek & stack.");
      })
      .finally(() => {
        setLoading(false);
      });
    return () => {
      controller.abort();
    };
  }, [loadAll]);

  const handleReloadPlugins = async (): Promise<void> => {
    setErrorMsg(null);
    setReloadingPlugins(true);
    try {
      const res = await reloadEffectPlugins();
      setPluginResult(res);
      await loadAll();
    } catch (err: unknown) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Gagal memuat ulang plugin.");
    } finally {
      setReloadingPlugins(false);
    }
  };

  const handleOverlayUpload = async (event: ChangeEvent<HTMLInputElement>): Promise<void> => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setErrorMsg(null);
    try {
      await uploadOverlayAsset(file);
      await loadAll();
    } catch (err: unknown) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Upload overlay gagal.");
    } finally {
      event.target.value = "";
    }
  };

  const handleDeleteStack = async (stackId: string): Promise<void> => {
    if (!window.confirm("Hapus Effect Stack ini?")) {
      return;
    }
    await deleteEffectStack(stackId);
    await loadAll();
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-slate-400 p-8">
        <Loader2 className="h-4 w-4 animate-spin text-emerald-400" />
        Memuat pustaka efek...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            Pustaka Efek Visual, Stack &amp; Plugin Offline
          </h2>
          <p className="text-xs text-slate-400">
            10 preset bawaan ter-vektorisasi (Audio-Reactive &amp; Timer), composite stacking, dan plugin Python di folder <code className="text-slate-200">plugins/</code>.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 cursor-pointer">
            <Upload className="h-3.5 w-3.5 text-sky-400" />
            Upload Overlay
            <input
              type="file"
              accept=".mp4,.mov,.webm,.png"
              className="hidden"
              onChange={(e) => {
                void handleOverlayUpload(e);
              }}
            />
          </label>
          <button
            type="button"
            disabled={reloadingPlugins}
            onClick={() => {
              void handleReloadPlugins();
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${reloadingPlugins ? "animate-spin" : ""}`} />
            Reload Plugins
          </button>
        </div>
      </div>

      {errorMsg !== null && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {pluginResult !== null && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
          Total efek tersedia: {pluginResult.total_available_effects} (plugin aktif:{" "}
          {pluginResult.loaded_plugin_ids.length}
          {pluginResult.errors.length > 0 ? `, error: ${String(pluginResult.errors.length)}` : ""}).
        </div>
      )}

      <EffectStudio
        presets={presets}
        onStackSaved={() => {
          void loadAll();
        }}
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Preset Tersedia ({presets.length})
          </h3>
          <div className="max-h-72 overflow-y-auto divide-y divide-slate-800/80">
            {presets.map((p) => (
              <div key={p.id} className="flex items-center justify-between gap-2 py-2.5 text-xs">
                <div>
                  <p className="font-medium text-slate-100">{p.name}</p>
                  <p className="font-mono text-[10px] text-slate-500">{p.effect_type}</p>
                </div>
                <span className="rounded-md bg-slate-950 px-2 py-0.5 text-[10px] text-slate-400 border border-slate-800">
                  {p.is_builtin ? "Built-in" : "Custom"}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
            <Layers className="h-3.5 w-3.5 text-emerald-400" />
            Effect Stacks Tersimpan ({stacks.length})
          </h3>
          {stacks.length === 0 ? (
            <p className="text-xs text-slate-500">Belum ada stack tersimpan.</p>
          ) : (
            <div className="space-y-2">
              {stacks.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <p className="font-medium text-slate-100">{s.name}</p>
                    <p className="text-[11px] text-slate-500">{s.layers.length} layer</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      void handleDeleteStack(s.id);
                    }}
                    className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-500/15 hover:text-rose-400 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {overlays.length > 0 && (
            <div className="pt-3 border-t border-slate-800 space-y-1">
              <p className="text-[11px] font-medium text-slate-400">
                Overlay Kustom ({overlays.length})
              </p>
              {overlays.map((o) => (
                <p key={o.file_name} className="truncate font-mono text-[10px] text-slate-500">
                  {o.file_name}
                </p>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
