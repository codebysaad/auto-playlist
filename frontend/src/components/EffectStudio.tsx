import { ArrowDown, ArrowUp, Layers, Loader2, Plus, Save, Trash2 } from "lucide-react";
import { type JSX, useState } from "react";
import { ApiClientError } from "../services/apiClient";
import { createEffectStack } from "../services/effectsClient";
import type {
  BlendMode,
  EffectPresetResponse,
  EffectStackLayerItem,
  EffectStackResponse,
  TriggerMode,
} from "../types/effects";

interface EffectStudioProps {
  presets: EffectPresetResponse[];
  onStackSaved: (stack: EffectStackResponse) => void;
}

export function EffectStudio({ presets, onStackSaved }: EffectStudioProps): JSX.Element {
  const [stackName, setStackName] = useState<string>("");
  const [layers, setLayers] = useState<EffectStackLayerItem[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState<string>("");
  const [saving, setSaving] = useState<boolean>(false);
  const [message, setMessage] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const byId = new Map(presets.map((p) => [p.id, p]));

  const addLayer = (): void => {
    const pid = selectedPresetId || presets[0]?.id;
    if (!pid) {
      return;
    }
    setLayers((prev) => [
      ...prev,
      {
        preset_id: pid,
        enabled: true,
        opacity: 0.9,
        blend_mode: "normal",
        trigger_mode_override: null,
        params_override: {},
        lfo_hz: 1.0,
      },
    ]);
  };

  const moveLayer = (index: number, delta: number): void => {
    setLayers((prev) => {
      const target = index + delta;
      if (target < 0 || target >= prev.length) {
        return prev;
      }
      const next = [...prev];
      const current = next[index];
      const swapped = next[target];
      if (!current || !swapped) {
        return prev;
      }
      next[index] = swapped;
      next[target] = current;
      return next;
    });
  };

  const updateLayer = (index: number, patch: Partial<EffectStackLayerItem>): void => {
    setLayers((prev) => prev.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  };

  const removeLayer = (index: number): void => {
    setLayers((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSaveStack = async (): Promise<void> => {
    setMessage(null);
    const trimmed = stackName.trim();
    if (!trimmed) {
      setMessage({ kind: "err", text: "Nama Effect Stack wajib diisi." });
      return;
    }
    if (layers.length === 0) {
      setMessage({ kind: "err", text: "Tambahkan minimal 1 layer efek ke dalam stack." });
      return;
    }
    setSaving(true);
    try {
      const created = await createEffectStack({ name: trimmed, layers });
      setStackName("");
      setLayers([]);
      onStackSaved(created);
      setMessage({ kind: "ok", text: `Effect stack "${created.name}" berhasil disimpan.` });
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setMessage({ kind: "err", text: `[${err.errorCode}] ${err.message}` });
      } else {
        setMessage({ kind: "err", text: "Gagal menyimpan effect stack." });
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <Layers className="h-4 w-4 text-emerald-400" />
          Stack Builder (Composite Multi-Efek)
        </h2>
        <span className="text-[11px] text-slate-500">
          Urutan atas ke bawah &bull; Toggle Audio-Reactive / Timer per layer
        </span>
      </div>

      <div className="flex flex-wrap gap-2">
        <select
          value={selectedPresetId}
          onChange={(e) => {
            setSelectedPresetId(e.target.value);
          }}
          className="flex-1 min-w-52 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
        >
          <option value="">(Pilih Preset Efek...)</option>
          {presets.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} {p.is_builtin ? "(Built-in)" : "(Custom)"}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={addLayer}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-800 border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-100 hover:bg-slate-700 cursor-pointer"
        >
          <Plus className="h-3.5 w-3.5 text-emerald-400" />
          Tambah Layer
        </button>
      </div>

      {layers.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-800 bg-slate-950/50 p-6 text-center text-xs text-slate-500">
          Belum ada layer. Pilih preset di atas lalu klik &ldquo;Tambah Layer&rdquo;.
        </p>
      ) : (
        <div className="space-y-2.5">
          {layers.map((layer, idx) => {
            const preset = byId.get(layer.preset_id);
            return (
              <div
                key={`${layer.preset_id}-${String(idx)}`}
                className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 flex flex-wrap items-center gap-3 text-xs"
              >
                <span className="font-mono text-slate-500 w-5">{idx + 1}.</span>
                <span className="font-medium text-slate-100 min-w-40 flex-1 truncate">
                  {preset?.name ?? layer.preset_id}
                </span>

                <select
                  value={layer.trigger_mode_override ?? preset?.trigger_mode ?? "audio_reactive"}
                  onChange={(e) => {
                    updateLayer(idx, { trigger_mode_override: e.target.value as TriggerMode });
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
                >
                  <option value="audio_reactive">Audio-Reactive</option>
                  <option value="timer">Timer LFO</option>
                </select>

                <select
                  value={layer.blend_mode}
                  onChange={(e) => {
                    updateLayer(idx, { blend_mode: e.target.value as BlendMode });
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
                >
                  <option value="normal">Normal</option>
                  <option value="screen">Screen</option>
                  <option value="add">Add</option>
                  <option value="multiply">Multiply</option>
                  <option value="overlay">Overlay</option>
                </select>

                <label className="flex items-center gap-1.5 text-[11px] text-slate-400">
                  Opasitas
                  <input
                    type="number"
                    min={0}
                    max={1}
                    step={0.05}
                    value={layer.opacity}
                    onChange={(e) => {
                      updateLayer(idx, { opacity: Number(e.target.value) });
                    }}
                    className="w-16 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-white"
                  />
                </label>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => {
                      moveLayer(idx, -1);
                    }}
                    className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
                  >
                    <ArrowUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      moveLayer(idx, 1);
                    }}
                    className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
                  >
                    <ArrowDown className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      removeLayer(idx);
                    }}
                    className="rounded-md p-1 text-slate-500 hover:bg-rose-500/15 hover:text-rose-400 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-800">
        <input
          type="text"
          value={stackName}
          onChange={(e) => {
            setStackName(e.target.value);
          }}
          placeholder="Nama Stack (mis. Club Night Bounce + Glow)"
          className="flex-1 min-w-52 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
        />
        <button
          type="button"
          disabled={saving}
          onClick={() => {
            void handleSaveStack();
          }}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
        >
          {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
          Simpan Stack
        </button>
      </div>

      {message !== null && (
        <p className={`text-xs ${message.kind === "ok" ? "text-emerald-300" : "text-rose-300"}`}>
          {message.text}
        </p>
      )}
    </section>
  );
}
