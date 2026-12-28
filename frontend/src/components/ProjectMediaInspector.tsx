import {
  AlertTriangle,
  Film,
  FolderOpen,
  FolderSearch,
  Image as ImageIcon,
  Loader2,
  Music,
} from "lucide-react";
import type { JSX } from "react";
import type {
  MediaAssetResponse,
  ProjectDetailResponse,
  ProjectScanResponse,
  VisualMode,
} from "../types/api";
import { formatDurationLabel, formatResolutionLabel } from "../utils/formatters";

interface ProjectMediaInspectorProps {
  project: ProjectDetailResponse;
  lastScan: ProjectScanResponse | null;
  isScanning: boolean;
  isUpdatingMode: boolean;
  isPickingFolder: boolean;
  onScanFolder: () => void;
  onSwitchMode: (mode: VisualMode) => void;
  onBrowseSourceFolder: () => void;
}

export function ProjectMediaInspector({
  project,
  lastScan,
  isScanning,
  isUpdatingMode,
  isPickingFolder,
  onScanFolder,
  onSwitchMode,
  onBrowseSourceFolder,
}: ProjectMediaInspectorProps): JSX.Element {
  const audioAssets: MediaAssetResponse[] = project.media_assets.filter(
    (a) => a.media_type === "audio",
  );
  const visualAssets: MediaAssetResponse[] = project.media_assets.filter(
    (a) => a.media_type === project.visual_mode,
  );
  const busy = isScanning || isUpdatingMode || isPickingFolder;

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap border-b border-slate-800 pb-5">
        <div className="space-y-1.5 min-w-0">
          <div className="flex items-center gap-2.5 flex-wrap">
            <h2 className="text-lg font-semibold text-white">{project.name}</h2>
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium border ${
                project.visual_mode === "video"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-sky-500/30 bg-sky-500/10 text-sky-300"
              }`}
            >
              {project.visual_mode === "video" ? (
                <Film className="h-3.5 w-3.5" />
              ) : (
                <ImageIcon className="h-3.5 w-3.5" />
              )}
              {project.visual_mode === "video" ? "Mode Video" : "Mode Gambar"}
            </span>
          </div>
          <p className="text-xs text-slate-400 break-all">
            <span className="text-slate-500">Sumber:</span> {project.source_dir}
          </p>
          <p className="text-xs text-slate-400 break-all">
            <span className="text-slate-500">Output:</span> {project.output_dir}
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950 p-1">
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (project.visual_mode !== "video") {
                  onSwitchMode("video");
                }
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                project.visual_mode === "video"
                  ? "bg-emerald-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Film className="h-3.5 w-3.5" />
              Mode Video
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (project.visual_mode !== "image") {
                  onSwitchMode("image");
                }
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                project.visual_mode === "image"
                  ? "bg-sky-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <ImageIcon className="h-3.5 w-3.5" />
              Mode Gambar
            </button>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={onBrowseSourceFolder}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50 cursor-pointer"
          >
            {isPickingFolder ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin text-emerald-400" />
            ) : (
              <FolderOpen className="h-3.5 w-3.5 text-emerald-400" />
            )}
            Ganti Folder
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={onScanFolder}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
          >
            {isScanning ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <FolderSearch className="h-3.5 w-3.5" />
            )}
            {isScanning ? "Memindai..." : "Scan Folder"}
          </button>
        </div>
      </div>

      {lastScan !== null && lastScan.project_id === project.id && lastScan.ignored_files_count > 0 && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div>
            <p className="font-medium">
              {lastScan.ignored_files_count} file di dalam folder sumber diabaikan sesuai filter{" "}
              {lastScan.visual_mode === "video" ? "Mode Video" : "Mode Gambar"}:
            </p>
            <ul className="mt-1 list-disc pl-4 text-amber-200/90 space-y-0.5">
              {lastScan.ignored_opposite_visual_count > 0 && (
                <li>
                  {lastScan.ignored_opposite_visual_count} file{" "}
                  {lastScan.visual_mode === "video" ? "gambar statis" : "video"} diabaikan (tidak
                  boleh dicampur).
                </li>
              )}
              {lastScan.ignored_unsupported_count > 0 && (
                <li>{lastScan.ignored_unsupported_count} file format non-media / tidak didukung.</li>
              )}
              {lastScan.ignored_corrupt_count > 0 && (
                <li>{lastScan.ignored_corrupt_count} file media rusak / gagal dibaca FFprobe.</li>
              )}
            </ul>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
              <Music className="h-4 w-4 text-emerald-400" />
              Aset Audio ({audioAssets.length})
            </h3>
            <span className="text-[11px] text-slate-500">MP3, WAV, FLAC, M4A, AAC, OGG, OPUS</span>
          </div>
          {audioAssets.length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">
              Belum ada audio terdeteksi. Klik &ldquo;Scan Folder&rdquo; untuk memindai file lagu.
            </p>
          ) : (
            <div className="max-h-80 overflow-y-auto divide-y divide-slate-800/70">
              {audioAssets.map((asset, idx) => (
                <div
                  key={asset.id}
                  className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className="w-5 text-right font-mono text-[11px] text-slate-500">
                      {idx + 1}.
                    </span>
                    <span className="truncate text-slate-200 font-medium">{asset.file_name}</span>
                  </div>
                  <span className="shrink-0 rounded-md bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-emerald-300 border border-slate-800">
                    {formatDurationLabel(asset.duration_sec)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/60 overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
              {project.visual_mode === "video" ? (
                <Film className="h-4 w-4 text-emerald-400" />
              ) : (
                <ImageIcon className="h-4 w-4 text-sky-400" />
              )}
              Aset {project.visual_mode === "video" ? "Video" : "Gambar"} ({visualAssets.length})
            </h3>
            <span className="text-[11px] text-slate-500">
              {project.visual_mode === "video" ? "MP4, MOV, MKV, WEBM, AVI" : "JPG, JPEG, PNG, WEBP"}
            </span>
          </div>
          {visualAssets.length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">
              Belum ada aset {project.visual_mode === "video" ? "video" : "gambar"} terdeteksi pada
              mode ini.
            </p>
          ) : (
            <div className="max-h-80 overflow-y-auto divide-y divide-slate-800/70">
              {visualAssets.map((asset) => (
                <div
                  key={asset.id}
                  className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
                >
                  <span className="truncate text-slate-200 font-medium">{asset.file_name}</span>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="rounded-md bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300 border border-slate-800">
                      {formatResolutionLabel(asset.width, asset.height, asset.fps)}
                    </span>
                    {project.visual_mode === "video" && (
                      <span className="rounded-md bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-emerald-300 border border-slate-800">
                        {formatDurationLabel(asset.duration_sec)}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
