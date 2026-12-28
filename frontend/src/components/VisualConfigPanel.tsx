import { Film, Image as ImageIcon, Loader2, Monitor, Save } from "lucide-react";
import { type FormEvent, type JSX, useEffect, useState } from "react";
import { ApiClientError, updateProject } from "../services/apiClient";
import type {
  AspectRatioMode,
  FallbackMode,
  ImageDurationMode,
  OutputFps,
  ProjectDetailResponse,
  VideoStrategy,
  VisualConfig,
} from "../types/api";

interface VisualConfigPanelProps {
  project: ProjectDetailResponse;
  onUpdated: (updated: ProjectDetailResponse) => void;
}

const RES_PRESETS: Array<{ label: string; w: number; h: number }> = [
  { label: "1080p Landscape (1920×1080)", w: 1920, h: 1080 },
  { label: "Shorts / Vertical (1080×1920)", w: 1080, h: 1920 },
  { label: "720p HD (1280×720)", w: 1280, h: 720 },
  { label: "4K UHD (3840×2160)", w: 3840, h: 2160 },
];

export function VisualConfigPanel({ project, onUpdated }: VisualConfigPanelProps): JSX.Element {
  const [cfg, setCfg] = useState<VisualConfig>(project.visual_config);
  const [saving, setSaving] = useState<boolean>(false);
  const [message, setMessage] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    setCfg(project.visual_config);
    setMessage(null);
  }, [project.id, project.visual_config]);

  const videoAssets = project.media_assets.filter((a) => a.media_type === "video");

  const handleSave = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setMessage(null);
    if (cfg.output_width % 2 !== 0 || cfg.output_height % 2 !== 0) {
      setMessage({ kind: "err", text: "Lebar dan tinggi resolusi output wajib bilangan genap." });
      return;
    }
    setSaving(true);
    try {
      const updated = await updateProject(project.id, { visual_config: cfg });
      onUpdated(updated);
      setMessage({ kind: "ok", text: "Pengaturan visual berhasil disimpan." });
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setMessage({ kind: "err", text: `[${err.errorCode}] ${err.message}` });
      } else {
        setMessage({ kind: "err", text: "Gagal menyimpan pengaturan visual." });
      }
    } finally {
      setSaving(false);
    }
  };

  const toggleHybridId = (id: string): void => {
    setCfg((prev) => {
      const exists = prev.hybrid_video_ids.includes(id);
      return {
        ...prev,
        hybrid_video_ids: exists
          ? prev.hybrid_video_ids.filter((item) => item !== id)
          : [...prev.hybrid_video_ids, id],
      };
    });
  };

  const inputClass =
    "mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none";

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <Monitor className="h-4 w-4 text-emerald-400" />
          Pengaturan Visual &amp; Output
        </h2>
        <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
          {project.visual_mode === "video" ? <Film className="h-3.5 w-3.5 text-emerald-400" /> : <ImageIcon className="h-3.5 w-3.5 text-sky-400" />}
          {project.visual_mode === "video" ? "Mode Video (Audio Di-mute)" : "Mode Gambar Statis"}
        </span>
      </div>

      <form
        onSubmit={(e) => {
          void handleSave(e);
        }}
        className="space-y-4"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <label className="text-xs text-slate-300 sm:col-span-2">
            Preset Resolusi
            <select
              value={`${String(cfg.output_width)}x${String(cfg.output_height)}`}
              onChange={(e) => {
                const hit = RES_PRESETS.find((p) => `${String(p.w)}x${String(p.h)}` === e.target.value);
                if (hit) {
                  setCfg((prev) => ({ ...prev, output_width: hit.w, output_height: hit.h }));
                }
              }}
              className={inputClass}
            >
              {RES_PRESETS.map((p) => (
                <option key={p.label} value={`${String(p.w)}x${String(p.h)}`}>
                  {p.label}
                </option>
              ))}
              {!RES_PRESETS.some((p) => p.w === cfg.output_width && p.h === cfg.output_height) && (
                <option value={`${String(cfg.output_width)}x${String(cfg.output_height)}`}>
                  Kustom ({cfg.output_width}×{cfg.output_height})
                </option>
              )}
            </select>
          </label>

          <label className="text-xs text-slate-300">
            FPS Output
            <select
              value={String(cfg.fps)}
              onChange={(e) => {
                setCfg((prev) => ({ ...prev, fps: Number(e.target.value) as OutputFps }));
              }}
              className={inputClass}
            >
              <option value="24">24 FPS</option>
              <option value="30">30 FPS</option>
              <option value="60">60 FPS</option>
            </select>
          </label>

          <label className="text-xs text-slate-300">
            Rasio Aspek
            <select
              value={cfg.aspect_ratio_mode}
              onChange={(e) => {
                setCfg((prev) => ({ ...prev, aspect_ratio_mode: e.target.value as AspectRatioMode }));
              }}
              className={inputClass}
            >
              <option value="fill_crop">Fill / Crop</option>
              <option value="fit_blur">Fit + Blurred Background</option>
              <option value="fit_black">Fit + Black Bars</option>
            </select>
          </label>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4 items-center">
          <label className="text-xs text-slate-300">
            Lebar (px genap)
            <input
              type="number"
              step={2}
              min={256}
              max={7680}
              value={cfg.output_width}
              onChange={(e) => {
                setCfg((prev) => ({ ...prev, output_width: Number(e.target.value) }));
              }}
              className={inputClass}
            />
          </label>
          <label className="text-xs text-slate-300">
            Tinggi (px genap)
            <input
              type="number"
              step={2}
              min={256}
              max={4320}
              value={cfg.output_height}
              onChange={(e) => {
                setCfg((prev) => ({ ...prev, output_height: Number(e.target.value) }));
              }}
              className={inputClass}
            />
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-300 pt-5 cursor-pointer">
            <input
              type="checkbox"
              checked={cfg.loop_visual}
              onChange={(e) => {
                setCfg((prev) => ({ ...prev, loop_visual: e.target.checked }));
              }}
              className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-emerald-500"
            />
            Looping Visual
          </label>
          <label className="text-xs text-slate-300">
            Fallback Looping OFF
            <select
              value={cfg.fallback_mode}
              onChange={(e) => {
                setCfg((prev) => ({ ...prev, fallback_mode: e.target.value as FallbackMode }));
              }}
              className={inputClass}
            >
              <option value="black_screen">Layar Hitam</option>
              <option value="freeze_frame">Freeze Frame Terakhir</option>
            </select>
          </label>
        </div>

        {project.visual_mode === "video" ? (
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 items-center">
              <label className="text-xs text-slate-300">
                Strategi Video
                <select
                  value={cfg.video_strategy}
                  onChange={(e) => {
                    setCfg((prev) => ({ ...prev, video_strategy: e.target.value as VideoStrategy }));
                  }}
                  className={inputClass}
                >
                  <option value="single_loop">Loop 1 Video Pilihan</option>
                  <option value="mix_all">Campur Semua Video</option>
                  <option value="hybrid">Hybrid (Subset Pilihan)</option>
                </select>
              </label>

              {cfg.video_strategy === "single_loop" && (
                <label className="text-xs text-slate-300">
                  Pilih Video
                  <select
                    value={cfg.selected_video_id ?? ""}
                    onChange={(e) => {
                      setCfg((prev) => ({
                        ...prev,
                        selected_video_id: e.target.value.length > 0 ? e.target.value : null,
                      }));
                    }}
                    className={inputClass}
                  >
                    <option value="">(Otomatis video pertama)</option>
                    {videoAssets.map((v) => (
                      <option key={v.id} value={v.id}>{v.file_name}</option>
                    ))}
                  </select>
                </label>
              )}

              {cfg.video_strategy !== "single_loop" && (
                <label className="flex items-center gap-2 text-xs text-slate-300 pt-5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={cfg.shuffle_videos}
                    onChange={(e) => {
                      setCfg((prev) => ({ ...prev, shuffle_videos: e.target.checked }));
                    }}
                    className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-emerald-500"
                  />
                  Acak Urutan Video
                </label>
              )}
            </div>

            {cfg.video_strategy === "hybrid" && videoAssets.length > 0 && (
              <div className="flex flex-wrap gap-2 pt-1">
                {videoAssets.map((v) => {
                  const active = cfg.hybrid_video_ids.includes(v.id);
                  return (
                    <button
                      key={v.id}
                      type="button"
                      onClick={() => {
                        toggleHybridId(v.id);
                      }}
                      className={`rounded-lg border px-2.5 py-1 text-[11px] cursor-pointer ${
                        active
                          ? "border-emerald-500 bg-emerald-500/15 text-emerald-200"
                          : "border-slate-700 bg-slate-900 text-slate-400"
                      }`}
                    >
                      {v.file_name}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ) : (
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 grid grid-cols-1 gap-3 sm:grid-cols-4 items-center">
            <label className="text-xs text-slate-300">
              Mode Durasi Gambar
              <select
                value={cfg.image_duration_mode}
                onChange={(e) => {
                  setCfg((prev) => ({ ...prev, image_duration_mode: e.target.value as ImageDurationMode }));
                }}
                className={inputClass}
              >
                <option value="even_split">Bagi Rata Total Audio</option>
                <option value="fixed_seconds">Durasi Tetap per Gambar</option>
              </select>
            </label>
            <label className="text-xs text-slate-300">
              Detik per Gambar
              <input
                type="number"
                step="0.5"
                min={0.5}
                max={600}
                disabled={cfg.image_duration_mode !== "fixed_seconds"}
                value={cfg.fixed_image_seconds}
                onChange={(e) => {
                  setCfg((prev) => ({ ...prev, fixed_image_seconds: Number(e.target.value) }));
                }}
                className={`${inputClass} disabled:opacity-40`}
              />
            </label>
            <label className="text-xs text-slate-300">
              Crossfade Gambar (dtk)
              <input
                type="number"
                step="0.2"
                min={0}
                max={10}
                value={cfg.image_crossfade_sec}
                onChange={(e) => {
                  setCfg((prev) => ({ ...prev, image_crossfade_sec: Number(e.target.value) }));
                }}
                className={inputClass}
              />
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-300 pt-5 cursor-pointer">
              <input
                type="checkbox"
                checked={cfg.ken_burns_enabled}
                onChange={(e) => {
                  setCfg((prev) => ({ ...prev, ken_burns_enabled: e.target.checked }));
                }}
                className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-sky-500"
              />
              Gerak Ken Burns
            </label>
          </div>
        )}

        <div className="flex items-center justify-between gap-3">
          {message !== null ? (
            <p className={`text-xs ${message.kind === "ok" ? "text-emerald-300" : "text-rose-300"}`}>
              {message.text}
            </p>
          ) : (
            <span />
          )}
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            Simpan Visual
          </button>
        </div>
      </form>
    </section>
  );
}
