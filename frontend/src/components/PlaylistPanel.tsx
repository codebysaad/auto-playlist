import { ChevronDown, ChevronRight, Film, ListMusic, Loader2, Shuffle, Trash2, Upload } from "lucide-react";
import { type ChangeEvent, type FormEvent, type JSX, useCallback, useEffect, useState } from "react";
import {
  ApiClientError,
  deleteAllVariations,
  deleteVariation,
  generateVariations,
  importVariationsJson,
  listVariations,
} from "../services/apiClient";
import type {
  VariationGenerateResponse,
  VariationImportResponse,
  VariationResponse,
  VisualConfig,
  VisualMode,
} from "../types/api";
import { formatDurationLabel } from "../utils/formatters";
import { VariationTracklist } from "./VariationTracklist";
import { VariationVisualModal } from "./VariationVisualModal";

interface PlaylistPanelProps {
  projectId: string;
  visualMode: VisualMode;
  projectVisualConfig: VisualConfig;
  audioCount: number;
  refreshToken: string;
  onVariationsChanged: () => void;
}

function describeError(err: unknown, fallback: string): string {
  if (err instanceof ApiClientError) {
    if (err.errorCode === "INSUFFICIENT_PERMUTATION_CAPACITY") {
      const remaining = err.details["remaining_capacity"];
      const total = err.details["total_capacity"];
      if (typeof remaining === "number" && typeof total === "number") {
        return `Kombinasi urutan tidak cukup: sisa ${String(remaining)} dari total ${String(total)} urutan unik. Kurangi jumlah variasi atau ubah jumlah lagu per playlist.`;
      }
    }
    return `[${err.errorCode}] ${err.message}`;
  }
  return fallback;
}

export function PlaylistPanel({
  projectId,
  visualMode,
  projectVisualConfig,
  audioCount,
  refreshToken,
  onVariationsChanged,
}: PlaylistPanelProps): JSX.Element {
  const [variations, setVariations] = useState<VariationResponse[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [songsInput, setSongsInput] = useState<string>(String(Math.min(10, Math.max(1, audioCount))));
  const [countInput, setCountInput] = useState<string>("5");
  const [seedInput, setSeedInput] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [summary, setSummary] = useState<VariationGenerateResponse | null>(null);
  const [importSummary, setImportSummary] = useState<VariationImportResponse | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [visualModalTarget, setVisualModalTarget] = useState<VariationResponse | null>(null);

  const reload = useCallback(
    async (signal?: AbortSignal): Promise<void> => {
      const items = await listVariations(projectId, signal);
      setVariations(items);
    },
    [projectId],
  );

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    reload(controller.signal)
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setErrorMsg(describeError(err, "Gagal memuat daftar variasi."));
      })
      .finally(() => {
        setLoading(false);
      });
    return () => {
      controller.abort();
    };
  }, [reload, refreshToken]);

  useEffect(() => {
    setSummary(null);
    setImportSummary(null);
    setExpandedId(null);
    setErrorMsg(null);
  }, [projectId]);

  const handleImportJson = async (event: ChangeEvent<HTMLInputElement>): Promise<void> => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    setErrorMsg(null);
    setSummary(null);
    setImportSummary(null);
    setBusy(true);
    try {
      const res = await importVariationsJson(projectId, file);
      setImportSummary(res);
      await reload();
      onVariationsChanged();
    } catch (err: unknown) {
      setErrorMsg(describeError(err, "Gagal mengimpor daftar playlist JSON."));
    } finally {
      setBusy(false);
    }
  };

  const handleGenerate = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setErrorMsg(null);
    const songs = Number.parseInt(songsInput, 10);
    const count = Number.parseInt(countInput, 10);
    const seedText = seedInput.trim();
    const seed = seedText.length > 0 ? Number.parseInt(seedText, 10) : null;

    if (!Number.isInteger(songs) || songs < 1 || songs > audioCount) {
      setErrorMsg(`Jumlah lagu per playlist harus 1 sampai ${String(audioCount)}.`);
      return;
    }
    if (!Number.isInteger(count) || count < 1) {
      setErrorMsg("Jumlah variasi minimal 1.");
      return;
    }
    if (seed !== null && (!Number.isInteger(seed) || seed < 0)) {
      setErrorMsg("Seed harus bilangan bulat ≥ 0 atau dikosongkan.");
      return;
    }

    setBusy(true);
    try {
      const result = await generateVariations(projectId, {
        songs_per_playlist: songs,
        variation_count: count,
        seed,
      });
      setSummary(result);
      await reload();
      onVariationsChanged();
    } catch (err: unknown) {
      setErrorMsg(describeError(err, "Gagal membuat variasi playlist."));
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (variation: VariationResponse | null): Promise<void> => {
    const question =
      variation === null
        ? `Hapus SEMUA ${String(variations.length)} variasi di project ini?`
        : `Hapus ${variation.name}?`;
    if (!window.confirm(question)) {
      return;
    }
    setErrorMsg(null);
    setBusy(true);
    try {
      if (variation === null) {
        await deleteAllVariations(projectId);
      } else {
        await deleteVariation(projectId, variation.id);
      }
      setSummary(null);
      await reload();
      onVariationsChanged();
    } catch (err: unknown) {
      setErrorMsg(describeError(err, "Gagal menghapus variasi."));
    } finally {
      setBusy(false);
    }
  };

  const inputClass =
    "mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none";

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <ListMusic className="h-4 w-4 text-emerald-400" />
          Generator Variasi Playlist ({variations.length})
        </h2>
        <div className="flex items-center gap-2">
          <label className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-500/20 cursor-pointer">
            <Upload className="h-3.5 w-3.5" />
            Import JSON
            <input
              type="file"
              accept=".json,application/json"
              disabled={busy || audioCount === 0}
              className="hidden"
              onChange={(e) => {
                void handleImportJson(e);
              }}
            />
          </label>
          {variations.length > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                void handleDelete(null);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 px-2.5 py-1.5 text-xs text-rose-300 hover:bg-rose-500/10 disabled:opacity-50 cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Hapus Semua
            </button>
          )}
        </div>
      </div>

      {audioCount === 0 ? (
        <p className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-400">
          Belum ada audio hasil scan. Jalankan &ldquo;Scan Folder&rdquo; terlebih dahulu.
        </p>
      ) : (
        <form
          onSubmit={(e) => {
            void handleGenerate(e);
          }}
          className="grid grid-cols-1 gap-3 sm:grid-cols-4 items-end"
        >
          <label className="text-xs text-slate-300">
            Lagu per playlist (maks. {audioCount})
            <input type="number" min={1} max={audioCount} value={songsInput} onChange={(e) => { setSongsInput(e.target.value); }} className={inputClass} />
          </label>
          <label className="text-xs text-slate-300">
            Jumlah variasi
            <input type="number" min={1} value={countInput} onChange={(e) => { setCountInput(e.target.value); }} className={inputClass} />
          </label>
          <label className="text-xs text-slate-300">
            Seed <span className="text-slate-500">(opsional)</span>
            <input type="number" min={0} value={seedInput} placeholder="acak" onChange={(e) => { setSeedInput(e.target.value); }} className={inputClass} />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 cursor-pointer"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Shuffle className="h-3.5 w-3.5" />}
            Generate Variasi
          </button>
        </form>
      )}

      {errorMsg !== null && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {importSummary !== null && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-100 space-y-1">
          <p>
            Import selesai: <strong>{importSummary.imported_count}</strong> playlist baru tersimpan
            {importSummary.skipped_duplicate_count > 0
              ? `, ${String(importSummary.skipped_duplicate_count)} duplikat dilewati`
              : ""}
            {importSummary.skipped_empty_count > 0
              ? `, ${String(importSummary.skipped_empty_count)} kosong dilewati`
              : ""}
            .
          </p>
          {importSummary.missing_tracks.length > 0 && (
            <p className="text-amber-300/90">
              {importSummary.missing_tracks.length} referensi lagu tidak ditemukan di folder (contoh:{" "}
              <code>{importSummary.missing_tracks[0]?.expected_file_name}</code>).
            </p>
          )}
        </div>
      )}

      {summary !== null && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
          {summary.generated_count} variasi baru ({summary.songs_per_playlist} lagu) tersimpan. Sisa
          urutan unik untuk {summary.songs_per_playlist} lagu: {summary.remaining_capacity_after} dari{" "}
          {summary.total_capacity}.
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin text-emerald-400" />
          Memuat variasi...
        </div>
      ) : variations.length === 0 ? (
        <p className="text-xs text-slate-500">Belum ada variasi tersimpan untuk project ini.</p>
      ) : (
        <div className="max-h-[32rem] overflow-y-auto rounded-xl border border-slate-800 divide-y divide-slate-800">
          {variations.map((variation) => {
            const isOpen = expandedId === variation.id;
            return (
              <div key={variation.id}>
                <div className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs hover:bg-slate-900">
                  <button
                    type="button"
                    onClick={() => {
                      setExpandedId(isOpen ? null : variation.id);
                    }}
                    className="flex flex-1 items-center gap-2 text-left min-w-0 cursor-pointer"
                  >
                    {isOpen ? (
                      <ChevronDown className="h-4 w-4 shrink-0 text-slate-400" />
                    ) : (
                      <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" />
                    )}
                    <span className="font-medium text-slate-100">{variation.name}</span>
                    <span className="text-slate-500">{variation.songs_count} lagu</span>
                    {(variation.visual_source_dir || variation.visual_config) && (
                      <span className="rounded-md bg-sky-500/15 px-1.5 py-0.5 text-[10px] text-sky-300 border border-sky-500/20">
                        visual khusus
                      </span>
                    )}
                    {variation.has_missing_tracks && (
                      <span className="rounded-md bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">
                        file hilang
                      </span>
                    )}
                  </button>
                  <button
                    type="button"
                    title="Atur folder & konfigurasi visual khusus playlist ini"
                    disabled={busy}
                    onClick={() => {
                      setVisualModalTarget(variation);
                    }}
                    className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] cursor-pointer ${
                      variation.visual_source_dir || variation.visual_config
                        ? "border-sky-500/40 bg-sky-500/10 text-sky-200 hover:bg-sky-500/20"
                        : "border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    <Film className="h-3 w-3" />
                    Visual
                  </button>
                  <span className="font-mono text-[11px] text-emerald-300">
                    {formatDurationLabel(variation.estimated_duration_sec)}
                  </span>
                  <button
                    type="button"
                    title="Hapus variasi"
                    disabled={busy}
                    onClick={() => {
                      void handleDelete(variation);
                    }}
                    className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-500/15 hover:text-rose-400 disabled:opacity-50 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                {isOpen && <VariationTracklist variation={variation} />}
              </div>
            );
          })}
        </div>
      )}

      {visualModalTarget !== null && (
        <VariationVisualModal
          projectId={projectId}
          visualMode={visualMode}
          projectVisualConfig={projectVisualConfig}
          variation={visualModalTarget}
          onClose={() => {
            setVisualModalTarget(null);
          }}
          onSaved={(updated) => {
            setVariations((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
            setVisualModalTarget(null);
            onVariationsChanged();
          }}
        />
      )}
    </section>
  );
}
