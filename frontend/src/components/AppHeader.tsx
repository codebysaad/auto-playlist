import {
  CheckCircle2,
  Cpu,
  Disc3,
  RefreshCw,
  ServerCrash,
  ShieldCheck,
  Zap,
} from "lucide-react";
import type { JSX } from "react";
import type { HardwareProbeResponse, HealthResponse } from "../types/api";

export type EngineStatus =
  | { kind: "loading" }
  | { kind: "ready"; health: HealthResponse; hardware: HardwareProbeResponse | null }
  | { kind: "error"; message: string };

interface AppHeaderProps {
  status: EngineStatus;
  onRefreshStatus: () => void;
}

export function AppHeader({ status, onRefreshStatus }: AppHeaderProps): JSX.Element {
  return (
    <header className="border-b border-slate-800 bg-slate-900/90 backdrop-blur">
      <div className="mx-auto max-w-7xl px-6 py-3.5 flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
            <Disc3 className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-semibold tracking-tight text-white">
                Playlist Gen&apos;s
              </h1>
              <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-300 border border-slate-700">
                <ShieldCheck className="h-3 w-3 text-emerald-400" />
                Offline Studio
              </span>
            </div>
            <p className="text-xs text-slate-400">
              Generator Variasi Playlist Audio &amp; Visual Lokal Tanpa AI
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap">
          {status.kind === "loading" && (
            <span className="inline-flex items-center gap-2 rounded-full border border-slate-700 bg-slate-800 px-3 py-1 text-xs text-slate-300">
              <RefreshCw className="h-3.5 w-3.5 animate-spin text-amber-400" />
              Memeriksa Engine...
            </span>
          )}

          {status.kind === "ready" && status.hardware !== null && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-800/80 px-3 py-1 text-xs text-slate-200">
              {status.hardware.gpu_acceleration_available ? (
                <Zap className="h-3.5 w-3.5 text-amber-400" />
              ) : (
                <Cpu className="h-3.5 w-3.5 text-sky-400" />
              )}
              <span>
                {status.hardware.preferred_encoder ?? "No Encoder"} &bull;{" "}
                {status.hardware.cpu_cores} Core
              </span>
            </span>
          )}

          {status.kind === "ready" && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              {status.health.os_platform} &bull; v{status.health.version}
            </span>
          )}

          {status.kind === "error" && (
            <span
              title={status.message}
              className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/10 px-3 py-1 text-xs font-medium text-rose-300"
            >
              <ServerCrash className="h-3.5 w-3.5 text-rose-400" />
              Backend Offline
            </span>
          )}

          <button
            type="button"
            onClick={onRefreshStatus}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 transition-colors cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Cek Ulang
          </button>
        </div>
      </div>
    </header>
  );
}
