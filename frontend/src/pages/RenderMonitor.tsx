import {
  Activity,
  AlertTriangle,
  Loader2,
  Play,
  RotateCcw,
  Square,
  Wifi,
  WifiOff,
} from "lucide-react";
import { type JSX, useCallback, useEffect, useState } from "react";
import { type RenderTelemetryEvent, useRenderStream } from "../hooks/useRenderStream";
import { ApiClientError, listProjects, listVariations } from "../services/apiClient";
import {
  cancelRenderJob,
  listRenderJobs,
  retryRenderJob,
  startRenderBatch,
  validateRenderBatch,
} from "../services/renderClient";
import type { FallbackMode, ProjectResponse, VariationResponse } from "../types/api";
import type { RenderJobResponse, RenderValidateIssue } from "../types/render";

export function RenderMonitor(): JSX.Element {
  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [projectId, setProjectId] = useState<string>("");
  const [variations, setVariations] = useState<VariationResponse[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [jobs, setJobs] = useState<RenderJobResponse[]>([]);
  const [maxParallel, setMaxParallel] = useState<number>(2);
  const [threadsPerWorker, setThreadsPerWorker] = useState<number>(2);
  const [useGpu, setUseGpu] = useState<boolean>(true);
  const [fallbackMode, setFallbackMode] = useState<FallbackMode>("black_screen");
  const [issues, setIssues] = useState<RenderValidateIssue[]>([]);
  const [starting, setStarting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadJobs = useCallback(async (signal?: AbortSignal): Promise<void> => {
    const items = await listRenderJobs(undefined, signal);
    setJobs(items);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([listProjects(controller.signal), listRenderJobs(undefined, controller.signal)])
      .then(([p, j]) => {
        setProjects(p);
        setProjectId(p[0]?.id ?? "");
        setJobs(j);
      })
      .catch(() => {});
    return () => {
      controller.abort();
    };
  }, []);

  useEffect(() => {
    if (!projectId) {
      setVariations([]);
      setSelectedIds([]);
      return;
    }
    const controller = new AbortController();
    listVariations(projectId, controller.signal)
      .then((vars) => {
        setVariations(vars);
        setSelectedIds(vars.slice(0, 2).map((v) => v.id));
      })
      .catch(() => {});
    return () => {
      controller.abort();
    };
  }, [projectId]);

  const handleSseEvent = useCallback((evt: RenderTelemetryEvent): void => {
    setJobs((prev) => {
      const idx = prev.findIndex((j) => j.id === evt.payload.id);
      if (idx === -1) {
        return prev;
      }
      const current = prev[idx];
      if (!current) {
        return prev;
      }
      const next = [...prev];
      next[idx] = { ...current, ...evt.payload };
      return next;
    });
  }, []);

  const { connected } = useRenderStream(handleSseEvent, true);

  const toggleVar = (id: string): void => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const executeStart = async (forceContinue: boolean): Promise<void> => {
    if (!projectId || selectedIds.length === 0) {
      setErrorMsg("Pilih project dan minimal 1 variasi untuk dirender.");
      return;
    }
    setErrorMsg(null);
    setStarting(true);
    try {
      if (!forceContinue) {
        const val = await validateRenderBatch(projectId, selectedIds);
        if (!val.ok) {
          setIssues(val.issues);
          if (val.error_code === "NO_VISUAL_ASSETS") {
            setErrorMsg(val.message);
          }
          setStarting(false);
          return;
        }
      }
      setIssues([]);
      await startRenderBatch({
        project_id: projectId,
        variation_ids: selectedIds,
        max_parallel_renders: maxParallel,
        threads_per_worker: threadsPerWorker,
        use_gpu: useGpu,
        force_continue: forceContinue,
        fallback_mode: forceContinue ? fallbackMode : null,
      });
      await loadJobs();
    } catch (err: unknown) {
      setErrorMsg(
        err instanceof ApiClientError ? `[${err.errorCode}] ${err.message}` : "Gagal memulai render.",
      );
    } finally {
      setStarting(false);
    }
  };

  const statusBadge = (status: RenderJobResponse["status"]): string => {
    if (status === "completed") return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
    if (status === "rendering" || status === "preparing") return "bg-sky-500/15 text-sky-300 border-sky-500/30";
    if (status === "failed" || status === "interrupted") return "bg-rose-500/15 text-rose-300 border-rose-500/30";
    return "bg-slate-800 text-slate-300 border-slate-700";
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Activity className="h-4 w-4 text-emerald-400" />
          Render Monitor &amp; Antrean Paralel
        </h2>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs ${
            connected
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
              : "border-slate-700 bg-slate-800 text-slate-400"
          }`}
        >
          {connected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
          {connected ? "SSE Terhubung" : "SSE Reconnecting"}
        </span>
      </div>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4 items-end">
          <label className="text-xs text-slate-300">
            Project
            <select
              value={projectId}
              onChange={(e) => {
                setProjectId(e.target.value);
              }}
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-300">
            Paralel Maks.
            <input type="number" min={1} max={8} value={maxParallel} onChange={(e) => { setMaxParallel(Number(e.target.value)); }} className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          </label>
          <label className="text-xs text-slate-300">
            Thread / Worker
            <input type="number" min={1} max={32} value={threadsPerWorker} onChange={(e) => { setThreadsPerWorker(Number(e.target.value)); }} className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white" />
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-300 pb-2 cursor-pointer">
            <input type="checkbox" checked={useGpu} onChange={(e) => { setUseGpu(e.target.checked); }} className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-emerald-500" />
            GPU Acceleration (auto-fallback CPU)
          </label>
        </div>

        {variations.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {variations.map((v) => {
              const active = selectedIds.includes(v.id);
              return (
                <button
                  key={v.id}
                  type="button"
                  onClick={() => {
                    toggleVar(v.id);
                  }}
                  className={`rounded-lg border px-2.5 py-1 text-xs cursor-pointer ${
                    active
                      ? "border-emerald-500 bg-emerald-500/15 text-emerald-200"
                      : "border-slate-700 bg-slate-950 text-slate-400"
                  }`}
                >
                  {v.name}
                </button>
              );
            })}
          </div>
        )}

        {issues.length > 0 && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 space-y-3 text-xs text-amber-200">
            <p className="font-semibold flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-400" />
              Visual lebih pendek dari audio (Looping OFF)
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <select value={fallbackMode} onChange={(e) => { setFallbackMode(e.target.value as FallbackMode); }} className="rounded-lg border border-amber-500/40 bg-slate-950 px-2.5 py-1.5 text-xs text-white">
                <option value="black_screen">Fallback: Layar Hitam</option>
                <option value="freeze_frame">Fallback: Freeze Frame Terakhir</option>
              </select>
              <button type="button" onClick={() => { void executeStart(true); }} className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-500 cursor-pointer">
                Paksa Lanjutkan Render
              </button>
            </div>
          </div>
        )}

        {errorMsg !== null && (
          <p className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-3.5 py-2 text-xs text-rose-200">
            {errorMsg}
          </p>
        )}

        <button
          type="button"
          disabled={starting || selectedIds.length === 0}
          onClick={() => {
            void executeStart(false);
          }}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
        >
          {starting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
          Mulai Render ({selectedIds.length} Variasi)
        </button>
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
          Riwayat &amp; Worker Aktif ({jobs.length})
        </h3>
        {jobs.length === 0 ? (
          <p className="text-xs text-slate-500">Belum ada job render.</p>
        ) : (
          <div className="space-y-2.5">
            {jobs.map((job) => (
              <div key={job.id} className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
                <div className="flex items-center justify-between gap-3 flex-wrap text-xs">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-white">{job.variation_name ?? job.variation_id}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadge(job.status)}`}>
                      {job.status}
                    </span>
                    {job.encoder_used && (
                      <span className="font-mono text-[10px] text-slate-400">{job.encoder_used}</span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-emerald-300">{job.progress_pct.toFixed(1)}%</span>
                    {job.eta_sec !== null && job.eta_sec > 0 && (
                      <span className="text-slate-500">ETA {job.eta_sec.toFixed(0)}s</span>
                    )}
                    {(job.status === "queued" || job.status === "preparing" || job.status === "rendering") && (
                      <button type="button" onClick={() => { void cancelRenderJob(job.id).then(() => loadJobs()); }} className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2 py-1 text-[11px] text-rose-300 cursor-pointer">
                        <Square className="h-3 w-3" /> Cancel
                      </button>
                    )}
                    {(job.status === "failed" || job.status === "cancelled" || job.status === "interrupted") && (
                      <button type="button" onClick={() => { void retryRenderJob(job.id).then(() => loadJobs()); }} className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 px-2 py-1 text-[11px] text-emerald-300 cursor-pointer">
                        <RotateCcw className="h-3 w-3" /> Retry
                      </button>
                    )}
                  </div>
                </div>
                <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                  <div className="h-full bg-emerald-500 transition-all" style={{ width: `${Math.min(100, Math.max(0, job.progress_pct))}%` }} />
                </div>
                {job.output_video_path && (
                  <p className="font-mono text-[10px] text-slate-500 break-all">
                    MP4: {job.output_video_path}
                  </p>
                )}
                {job.error_message && (
                  <p className="text-[11px] text-rose-300">{job.error_message}</p>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
