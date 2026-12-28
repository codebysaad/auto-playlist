import { Film, FolderKanban, Image as ImageIcon, Loader2, Music, Plus, Trash2 } from "lucide-react";
import type { JSX } from "react";
import type { ProjectResponse } from "../types/api";
import { formatTimestampId } from "../utils/formatters";

interface ProjectSidebarProps {
  projects: ProjectResponse[];
  loading: boolean;
  selectedId: string | null;
  onCreate: () => void;
  onSelect: (projectId: string) => void;
  onDelete: (project: ProjectResponse) => void;
}

export function ProjectSidebar({
  projects,
  loading,
  selectedId,
  onCreate,
  onSelect,
  onDelete,
}: ProjectSidebarProps): JSX.Element {
  return (
    <aside className="lg:col-span-4 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <FolderKanban className="h-4 w-4 text-emerald-400" />
          Daftar Project ({projects.length})
        </h2>
        <button
          type="button"
          onClick={onCreate}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 transition-colors cursor-pointer"
        >
          <Plus className="h-3.5 w-3.5" />
          Project Baru
        </button>
      </div>

      {loading ? (
        <div className="flex items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-xs text-slate-400 gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-emerald-400" />
          Memuat project...
        </div>
      ) : projects.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center space-y-3">
          <p className="text-sm font-medium text-slate-300">Belum ada project tersimpan</p>
          <p className="text-xs text-slate-500">
            Buat project pertama Anda dan pilih folder lokal berisi lagu &amp; aset visual.
          </p>
          <button
            type="button"
            onClick={onCreate}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 cursor-pointer"
          >
            <Plus className="h-3.5 w-3.5" />
            Buat Project Pertama
          </button>
        </div>
      ) : (
        <div className="space-y-2.5">
          {projects.map((item) => (
            <div
              key={item.id}
              onClick={() => {
                onSelect(item.id);
              }}
              className={`group rounded-2xl border p-4 transition-colors cursor-pointer ${
                selectedId === item.id
                  ? "border-emerald-500/60 bg-slate-900"
                  : "border-slate-800 bg-slate-900/40 hover:border-slate-700"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-white">{item.name}</p>
                  <p className="mt-0.5 truncate text-[11px] text-slate-500">{item.source_dir}</p>
                </div>
                <button
                  type="button"
                  title="Hapus Project"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDelete(item);
                  }}
                  className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-500/15 hover:text-rose-400 cursor-pointer"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="mt-3 flex items-center justify-between gap-2 text-[11px] text-slate-400">
                <div className="flex items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded-md bg-slate-950 px-2 py-0.5 border border-slate-800 text-slate-300">
                    <Music className="h-3 w-3 text-emerald-400" />
                    {item.audio_count}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-md bg-slate-950 px-2 py-0.5 border border-slate-800 text-slate-300">
                    {item.visual_mode === "video" ? (
                      <Film className="h-3 w-3 text-emerald-400" />
                    ) : (
                      <ImageIcon className="h-3 w-3 text-sky-400" />
                    )}
                    {item.visual_count}
                  </span>
                  <span className="rounded-md bg-slate-950 px-2 py-0.5 border border-slate-800 text-slate-300">
                    {item.variation_count} variasi
                  </span>
                </div>
                <span className="text-slate-500">{formatTimestampId(item.updated_at)}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </aside>
  );
}
