import { Film, FolderOpen, Image as ImageIcon, Loader2, Plus, X } from "lucide-react";
import { type FormEvent, type JSX, useState } from "react";
import { ApiClientError, createProject, pickLocalFolder } from "../services/apiClient";
import type { ProjectDetailResponse, VisualMode } from "../types/api";

import { PlaylistJsonPicker } from "./PlaylistJsonPicker";

interface CreateProjectModalProps {
  onClose: () => void;
  onCreated: (
    project: ProjectDetailResponse,
    autoScan: boolean,
    playlistJsonFile: File | null,
  ) => Promise<void>;
}

export function CreateProjectModal({
  onClose,
  onCreated,
}: CreateProjectModalProps): JSX.Element {
  const [name, setName] = useState<string>("");
  const [sourceDir, setSourceDir] = useState<string>("");
  const [outputDir, setOutputDir] = useState<string>("");
  const [visualMode, setVisualMode] = useState<VisualMode>("video");
  const [autoScan, setAutoScan] = useState<boolean>(true);
  const [playlistJsonFile, setPlaylistJsonFile] = useState<File | null>(null);
  const [pickingField, setPickingField] = useState<"source" | "output" | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleBrowse = async (target: "source" | "output"): Promise<void> => {
    setErrorMsg(null);
    setPickingField(target);
    try {
      const currentVal = target === "source" ? sourceDir.trim() : outputDir.trim();
      const result = await pickLocalFolder({
        title:
          target === "source"
            ? "Pilih Folder Sumber Media (Audio + Visual)"
            : "Pilih Folder Output Render",
        initial_dir: currentVal.length > 0 ? currentVal : null,
      });
      if (!result.cancelled && result.path) {
        if (target === "source") {
          setSourceDir(result.path);
        } else {
          setOutputDir(result.path);
        }
      }
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setErrorMsg(`[${err.errorCode}] ${err.message}`);
      } else {
        setErrorMsg("Gagal membuka dialog pemilihan folder. Silakan ketik path secara manual.");
      }
    } finally {
      setPickingField(null);
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setErrorMsg(null);

    const trimmedName = name.trim();
    const trimmedSource = sourceDir.trim();
    const trimmedOutput = outputDir.trim();

    if (!trimmedName) {
      setErrorMsg("Nama project wajib diisi.");
      return;
    }
    if (!trimmedSource) {
      setErrorMsg("Folder sumber media wajib dipilih atau diisi.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await createProject({
        name: trimmedName,
        source_dir: trimmedSource,
        output_dir: trimmedOutput.length > 0 ? trimmedOutput : null,
        visual_mode: visualMode,
      });
      await onCreated(created, autoScan || playlistJsonFile !== null, playlistJsonFile);
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setErrorMsg(`[${err.errorCode}] ${err.message}`);
      } else {
        setErrorMsg("Gagal menyimpan project baru ke database lokal.");
      }
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs">
      <div className="w-full max-w-xl rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div>
            <h2 className="text-base font-semibold text-white">Buat Project Baru</h2>
            <p className="text-xs text-slate-400">
              Pilih folder sumber lokal dan tentukan mode visual project (Video atau Gambar).
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200 cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form
          onSubmit={(e) => {
            void handleSubmit(e);
          }}
          className="space-y-5 px-6 py-5"
        >
          {errorMsg !== null && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}

          <div>
            <label htmlFor="project-name" className="block text-xs font-medium text-slate-300">
              Nama Project
            </label>
            <input
              id="project-name"
              type="text"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
              }}
              placeholder="Contoh: Lo-Fi Study Vol. 1"
              className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="source-dir" className="block text-xs font-medium text-slate-300">
              Folder Sumber Media (Audio + Visual)
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                id="source-dir"
                type="text"
                value={sourceDir}
                onChange={(e) => {
                  setSourceDir(e.target.value);
                }}
                placeholder="C:\Media\PlaylistBahan atau klik Browse..."
                className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              />
              <button
                type="button"
                disabled={pickingField !== null || submitting}
                onClick={() => {
                  void handleBrowse("source");
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-100 hover:bg-slate-700 disabled:opacity-50 cursor-pointer"
              >
                {pickingField === "source" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-emerald-400" />
                ) : (
                  <FolderOpen className="h-3.5 w-3.5 text-emerald-400" />
                )}
                Browse
              </button>
            </div>
          </div>

          <div>
            <label htmlFor="output-dir" className="block text-xs font-medium text-slate-300">
              Folder Output Render <span className="text-slate-500">(Opsional)</span>
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                id="output-dir"
                type="text"
                value={outputDir}
                onChange={(e) => {
                  setOutputDir(e.target.value);
                }}
                placeholder="Kosongkan untuk memakai workspace/outputs default"
                className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              />
              <button
                type="button"
                disabled={pickingField !== null || submitting}
                onClick={() => {
                  void handleBrowse("output");
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-100 hover:bg-slate-700 disabled:opacity-50 cursor-pointer"
              >
                {pickingField === "output" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-sky-400" />
                ) : (
                  <FolderOpen className="h-3.5 w-3.5 text-sky-400" />
                )}
                Browse
              </button>
            </div>
          </div>

          <div>
            <span className="block text-xs font-medium text-slate-300">
              Mode Visual Project (Tidak Boleh Campur Video &amp; Gambar)
            </span>
            <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => {
                  setVisualMode("video");
                }}
                className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                  visualMode === "video"
                    ? "border-emerald-500 bg-emerald-500/10 text-white"
                    : "border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-700"
                }`}
              >
                <Film className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                <div>
                  <p className="text-xs font-semibold text-slate-100">Mode Video</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Memindai MP4, MOV, MKV, WEBM, AVI. File gambar otomatis diabaikan.
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={() => {
                  setVisualMode("image");
                }}
                className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                  visualMode === "image"
                    ? "border-sky-500 bg-sky-500/10 text-white"
                    : "border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-700"
                }`}
              >
                <ImageIcon className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
                <div>
                  <p className="text-xs font-semibold text-slate-100">Mode Gambar</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Memindai JPG, JPEG, PNG, WEBP. File video otomatis diabaikan.
                  </p>
                </div>
              </button>
            </div>
          </div>

          <PlaylistJsonPicker
            file={playlistJsonFile}
            disabled={submitting}
            onChange={(file) => {
              setPlaylistJsonFile(file);
              if (file !== null) {
                setAutoScan(true);
              }
            }}
          />

          <label className="flex items-center gap-2.5 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={autoScan || playlistJsonFile !== null}
              disabled={playlistJsonFile !== null}
              onChange={(e) => {
                setAutoScan(e.target.checked);
              }}
              className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-emerald-500"
            />
            Pindai aset audio &amp; visual secara otomatis setelah project dibuat
          </label>

          <div className="flex items-center justify-end gap-2.5 border-t border-slate-800 pt-4">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-xl border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-700 cursor-pointer"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
            >
              {submitting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
              Simpan Project
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
