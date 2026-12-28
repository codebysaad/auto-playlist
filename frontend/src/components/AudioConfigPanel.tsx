import { Loader2, Save, Volume2 } from "lucide-react";
import { type FormEvent, type JSX, useEffect, useState } from "react";
import { ApiClientError, updateProject } from "../services/apiClient";
import type { AudioConfig, ProjectDetailResponse } from "../types/api";

interface AudioConfigPanelProps {
  project: ProjectDetailResponse;
  onUpdated: (updated: ProjectDetailResponse) => void;
}

export function AudioConfigPanel({ project, onUpdated }: AudioConfigPanelProps): JSX.Element {
  const [targetLufs, setTargetLufs] = useState<string>(String(project.audio_config.target_lufs));
  const [crossfadeSec, setCrossfadeSec] = useState<string>(String(project.audio_config.crossfade_sec));
  const [truePeak, setTruePeak] = useState<string>(String(project.audio_config.true_peak_dbtp));
  const [saving, setSaving] = useState<boolean>(false);
  const [message, setMessage] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    setTargetLufs(String(project.audio_config.target_lufs));
    setCrossfadeSec(String(project.audio_config.crossfade_sec));
    setTruePeak(String(project.audio_config.true_peak_dbtp));
    setMessage(null);
  }, [project.id, project.audio_config]);

  const handleSave = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setMessage(null);
    const lufs = Number.parseFloat(targetLufs);
    const cf = Number.parseFloat(crossfadeSec);
    const tp = Number.parseFloat(truePeak);

    if (!Number.isFinite(lufs) || lufs < -30 || lufs > -5) {
      setMessage({ kind: "err", text: "Target LUFS harus di antara -30.0 hingga -5.0." });
      return;
    }
    if (!Number.isFinite(cf) || cf < 0 || cf > 15) {
      setMessage({ kind: "err", text: "Durasi crossfade harus di antara 0.0 hingga 15.0 detik." });
      return;
    }
    if (!Number.isFinite(tp) || tp < -6 || tp > 0) {
      setMessage({ kind: "err", text: "True Peak harus di antara -6.0 hingga 0.0 dBTP." });
      return;
    }

    const nextAudio: AudioConfig = {
      target_lufs: lufs,
      crossfade_sec: cf,
      true_peak_dbtp: tp,
    };

    setSaving(true);
    try {
      const updated = await updateProject(project.id, { audio_config: nextAudio });
      onUpdated(updated);
      setMessage({ kind: "ok", text: "Pengaturan audio berhasil disimpan ke project." });
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setMessage({ kind: "err", text: `[${err.errorCode}] ${err.message}` });
      } else {
        setMessage({ kind: "err", text: "Gagal menyimpan pengaturan audio." });
      }
    } finally {
      setSaving(false);
    }
  };

  const inputClass =
    "mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none";

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <Volume2 className="h-4 w-4 text-emerald-400" />
          Pengaturan Audio (Normalisasi LUFS &amp; Crossfade)
        </h2>
        <span className="text-[11px] text-slate-500">48 kHz Stereo &bull; EBU R128 Two-Pass</span>
      </div>

      <form
        onSubmit={(e) => {
          void handleSave(e);
        }}
        className="grid grid-cols-1 gap-4 sm:grid-cols-4 items-end"
      >
        <label className="text-xs text-slate-300">
          Target LUFS (-30 s.d. -5)
          <input
            type="number"
            step="0.5"
            min={-30}
            max={-5}
            value={targetLufs}
            onChange={(e) => {
              setTargetLufs(e.target.value);
            }}
            className={inputClass}
          />
        </label>

        <label className="text-xs text-slate-300">
          Durasi Crossfade (detik)
          <input
            type="number"
            step="0.5"
            min={0}
            max={15}
            value={crossfadeSec}
            onChange={(e) => {
              setCrossfadeSec(e.target.value);
            }}
            className={inputClass}
          />
        </label>

        <label className="text-xs text-slate-300">
          True Peak (dBTP)
          <input
            type="number"
            step="0.1"
            min={-6}
            max={0}
            value={truePeak}
            onChange={(e) => {
              setTruePeak(e.target.value);
            }}
            className={inputClass}
          />
        </label>

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
        >
          {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
          Simpan Audio
        </button>
      </form>

      {message !== null && (
        <p
          className={`rounded-xl border px-3.5 py-2 text-xs ${
            message.kind === "ok"
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
              : "border-rose-500/30 bg-rose-950/40 text-rose-200"
          }`}
        >
          {message.text}
        </p>
      )}
    </section>
  );
}
