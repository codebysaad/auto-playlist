import { Film, Loader2, Play } from "lucide-react";
import { type FormEvent, type JSX, useEffect, useState } from "react";
import { ApiClientError, listVariations } from "../services/apiClient";
import { listEffectStacks } from "../services/effectsClient";
import { generatePreviewClip } from "../services/renderClient";
import type { VariationResponse } from "../types/api";
import type { EffectStackResponse } from "../types/effects";
import type { PreviewResponse } from "../types/render";

interface PreviewPlayerProps {
  projectId: string;
  activeStackId: string | null;
}

export function PreviewPlayer({ projectId, activeStackId }: PreviewPlayerProps): JSX.Element {
  const [variations, setVariations] = useState<VariationResponse[]>([]);
  const [stacks, setStacks] = useState<EffectStackResponse[]>([]);
  const [variationId, setVariationId] = useState<string>("");
  const [stackId, setStackId] = useState<string>(activeStackId ?? "");
  const [startSec, setStartSec] = useState<string>("0");
  const [durationSec, setDurationSec] = useState<string>("6");
  const [resolution, setResolution] = useState<"480p" | "720p">("480p");
  const [rendering, setRendering] = useState<boolean>(false);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([listVariations(projectId, controller.signal), listEffectStacks(controller.signal)])
      .then(([vars, stks]) => {
        setVariations(vars);
        setStacks(stks);
        setVariationId(vars[0]?.id ?? "");
      })
      .catch(() => {
        // Silent ignore on abort/initial empty state.
      });
    setPreview(null);
    setErrorMsg(null);
    return () => {
      controller.abort();
    };
  }, [projectId]);

  const handleGenerate = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (!variationId) {
      setErrorMsg("Pilih variasi playlist terlebih dahulu.");
      return;
    }
    setErrorMsg(null);
    setRendering(true);
    try {
      const res = await generatePreviewClip(projectId, {
        variation_id: variationId,
        start_sec: Math.max(0, Number.parseFloat(startSec) || 0),
        duration_sec: Math.min(15, Math.max(2, Number.parseFloat(durationSec) || 6)),
        resolution,
        stack_id: stackId.length > 0 ? stackId : null,
      });
      setPreview(res);
    } catch (err: unknown) {
      setErrorMsg(
        err instanceof ApiClientError ? `[${err.errorCode}] ${err.message}` : "Gagal merender klip preview.",
      );
    } finally {
      setRendering(false);
    }
  };

  const inputClass =
    "mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none";

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <Film className="h-4 w-4 text-emerald-400" />
          Fast Test-Clip Preview
        </h2>
        <span className="text-[11px] text-slate-500">Render cepat 480p / 720p dengan audio &amp; efek asli</span>
      </div>

      <form
        onSubmit={(e) => {
          void handleGenerate(e);
        }}
        className="grid grid-cols-1 gap-3 sm:grid-cols-5 items-end"
      >
        <label className="text-xs text-slate-300">
          Variasi
          <select value={variationId} onChange={(e) => { setVariationId(e.target.value); }} className={inputClass}>
            {variations.length === 0 && <option value="">(Belum ada variasi)</option>}
            {variations.map((v) => (
              <option key={v.id} value={v.id}>{v.name}</option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-300">
          Effect Stack
          <select value={stackId} onChange={(e) => { setStackId(e.target.value); }} className={inputClass}>
            <option value="">(Tanpa Efek)</option>
            {stacks.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-300">
          Mulai (dtk)
          <input type="number" min={0} step={1} value={startSec} onChange={(e) => { setStartSec(e.target.value); }} className={inputClass} />
        </label>
        <label className="text-xs text-slate-300">
          Durasi &amp; Resolusi
          <div className="flex gap-1.5 mt-1">
            <input type="number" min={2} max={15} value={durationSec} onChange={(e) => { setDurationSec(e.target.value); }} className="w-16 rounded-xl border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-white" />
            <select value={resolution} onChange={(e) => { setResolution(e.target.value as "480p" | "720p"); }} className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-white">
              <option value="480p">480p</option>
              <option value="720p">720p</option>
            </select>
          </div>
        </label>
        <button
          type="submit"
          disabled={rendering || variations.length === 0}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
        >
          {rendering ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
          Render Preview
        </button>
      </form>

      {errorMsg !== null && (
        <p className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-3.5 py-2 text-xs text-rose-200">
          {errorMsg}
        </p>
      )}

      {preview !== null && (
        <div className="space-y-2 pt-2">
          <video
            key={preview.clip_id}
            src={preview.url}
            controls
            autoPlay
            className="w-full max-h-96 rounded-xl border border-slate-800 bg-black"
          />
          <p className="text-[11px] text-slate-400">
            {preview.width}×{preview.height} &bull; {preview.duration_sec}s &bull; Encoder: {preview.encoder_used}
          </p>
        </div>
      )}
    </section>
  );
}
