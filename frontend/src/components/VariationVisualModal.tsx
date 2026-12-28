import { Film, FolderOpen, Image as ImageIcon, Loader2, RotateCcw, Save, X } from "lucide-react";
import { type FormEvent, type JSX, useState } from "react";
import {
  ApiClientError,
  pickLocalFolder,
  updateVariationVisual,
} from "../services/apiClient";
import type {
  AspectRatioMode,
  FallbackMode,
  ImageDurationMode,
  VariationResponse,
  VideoStrategy,
  VisualConfig,
  VisualMode,
} from "../types/api";

interface VariationVisualModalProps {
  projectId: string;
  visualMode: VisualMode;
  projectVisualConfig: VisualConfig;
  variation: VariationResponse;
  onClose: () => void;
  onSaved: (updated: VariationResponse) => void;
}

export function VariationVisualModal({
  projectId,
  visualMode,
  projectVisualConfig,
  variation,
  onClose,
  onSaved,
}: VariationVisualModalProps): JSX.Element {
  const [sourceDir, setSourceDir] = useState<string>(variation.visual_source_dir ?? "");
  const [useCustomCfg, setUseCustomCfg] = useState<boolean>(variation.visual_config !== null);
  const [cfg, setCfg] = useState<VisualConfig>(
    variation.visual_config ?? { ...projectVisualConfig, video_strategy: "mix_all", shuffle_videos: false, loop_visual: true },
  );
  const [picking, setPicking] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleBrowse = async (): Promise<void> => {
    setErrorMsg(null);
    setPicking(true);
    try {
      const picked = await pickLocalFolder({
        title: `Pilih Folder Visual untuk ${variation.name}`,
        initial_dir: sourceDir.trim().length > 0 ? sourceDir.trim() : null,
      });
      if (!picked.cancelled && picked.path) {
        setSourceDir(picked.path);
      }
    } catch (err: unknown) {
      setErrorMsg(
        err instanceof ApiClientError ? `[${err.errorCode}] ${err.message}` : "Gagal membuka folder picker.",
      );
    } finally {
      setPicking(false);
    }
  };

  const handleSave = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setErrorMsg(null);
    setSaving(true);
    try {
      const trimmedDir = sourceDir.trim();
      const updated = await updateVariationVisual(projectId, variation.id, {
        visual_source_dir: trimmedDir.length > 0 ? trimmedDir : null,
        visual_config: useCustomCfg ? cfg : null,
      });
      onSaved(updated);
    } catch (err: unknown) {
      setErrorMsg(
        err instanceof ApiClientError ? `[${err.errorCode}] ${err.message}` : "Gagal menyimpan visual playlist.",
      );
      setSaving(false);
    }
  };

  const handleReset = async (): Promise<void> => {
    setErrorMsg(null);
    setSaving(true);
    try {
      const updated = await updateVariationVisual(projectId, variation.id, {
        visual_source_dir: null,
        visual_config: null,
      });
      onSaved(updated);
    } catch (err: unknown) {
      setErrorMsg(
        err instanceof ApiClientError ? `[${err.errorCode}] ${err.message}` : "Gagal mereset pengaturan.",
      );
      setSaving(false);
    }
  };

  const inputClass =
    "mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2 min-w-0">
            {visualMode === "video" ? (
              <Film className="h-4 w-4 shrink-0 text-emerald-400" />
            ) : (
              <ImageIcon className="h-4 w-4 shrink-0 text-sky-400" />
            )}
            <div className="min-w-0">
              <h2 className="truncate text-sm font-semibold text-white">
                Visual Khusus — {variation.name}
              </h2>
              <p className="text-[11px] text-slate-400">
                Atur folder {visualMode === "video" ? "video" : "gambar"} &amp; aturan looping khusus untuk playlist ini.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form
          onSubmit={(e) => {
            void handleSave(e);
          }}
          className="space-y-4 px-6 py-5"
        >
          {errorMsg !== null && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-3.5 py-2.5 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-300">
              Folder {visualMode === "video" ? "Video" : "Gambar"} Khusus Playlist
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                type="text"
                value={sourceDir}
                onChange={(e) => {
                  setSourceDir(e.target.value);
                }}
                placeholder="Kosongkan untuk memakai aset visual default Project"
                className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              />
              <button
                type="button"
                disabled={picking || saving}
                onClick={() => {
                  void handleBrowse();
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-100 hover:bg-slate-700 cursor-pointer"
              >
                {picking ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-emerald-400" />
                ) : (
                  <FolderOpen className="h-3.5 w-3.5 text-emerald-400" />
                )}
                Browse
              </button>
            </div>
            <p className="mt-1 text-[11px] text-slate-500">
              File di folder ini dibaca berurutan alfabetis (mis. <code>01.mp4</code> s.d. <code>10.mp4</code>).
            </p>
          </div>

          <label className="flex items-center gap-2 text-xs text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={useCustomCfg}
              onChange={(e) => {
                setUseCustomCfg(e.target.checked);
              }}
              className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-emerald-500"
            />
            Override pengaturan visual (strategi, urutan &amp; looping) untuk playlist ini
          </label>

          {useCustomCfg && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                {visualMode === "video" ? (
                  <label className="text-xs text-slate-300">
                    Strategi Video
                    <select
                      value={cfg.video_strategy}
                      onChange={(e) => {
                        setCfg((p) => ({ ...p, video_strategy: e.target.value as VideoStrategy }));
                      }}
                      className={inputClass}
                    >
                      <option value="mix_all">Semua Video Berurutan</option>
                      <option value="single_loop">Loop 1 Video Pertama</option>
                    </select>
                  </label>
                ) : (
                  <label className="text-xs text-slate-300">
                    Mode Durasi Gambar
                    <select
                      value={cfg.image_duration_mode}
                      onChange={(e) => {
                        setCfg((p) => ({ ...p, image_duration_mode: e.target.value as ImageDurationMode }));
                      }}
                      className={inputClass}
                    >
                      <option value="even_split">Bagi Rata Audio</option>
                      <option value="fixed_seconds">Durasi Tetap</option>
                    </select>
                  </label>
                )}

                <label className="text-xs text-slate-300">
                  Rasio Aspek
                  <select
                    value={cfg.aspect_ratio_mode}
                    onChange={(e) => {
                      setCfg((p) => ({ ...p, aspect_ratio_mode: e.target.value as AspectRatioMode }));
                    }}
                    className={inputClass}
                  >
                    <option value="fill_crop">Fill / Crop</option>
                    <option value="fit_blur">Fit + Blur BG</option>
                    <option value="fit_black">Fit + Black Bars</option>
                  </select>
                </label>
              </div>

              <div className="grid grid-cols-2 gap-3 items-center">
                <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={cfg.loop_visual}
                    onChange={(e) => {
                      setCfg((p) => ({ ...p, loop_visual: e.target.checked }));
                    }}
                    className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-emerald-500"
                  />
                  Looping Visual
                </label>

                {visualMode === "video" ? (
                  <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={cfg.shuffle_videos}
                      onChange={(e) => {
                        setCfg((p) => ({ ...p, shuffle_videos: e.target.checked }));
                      }}
                      className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-emerald-500"
                    />
                    Acak Urutan Video
                  </label>
                ) : (
                  <label className="text-xs text-slate-300">
                    Fallback Looping OFF
                    <select
                      value={cfg.fallback_mode}
                      onChange={(e) => {
                        setCfg((p) => ({ ...p, fallback_mode: e.target.value as FallbackMode }));
                      }}
                      className={inputClass}
                    >
                      <option value="black_screen">Layar Hitam</option>
                      <option value="freeze_frame">Freeze Frame</option>
                    </select>
                  </label>
                )}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between gap-2 border-t border-slate-800 pt-4">
            <button
              type="button"
              disabled={saving}
              onClick={() => {
                void handleReset();
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs text-slate-300 hover:bg-slate-700 cursor-pointer"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Default
            </button>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={saving}
                onClick={onClose}
                className="rounded-xl border border-slate-700 px-3.5 py-2 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer"
              >
                Batal
              </button>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
              >
                {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                Simpan Visual
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
