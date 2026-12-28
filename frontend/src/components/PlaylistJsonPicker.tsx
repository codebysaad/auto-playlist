import { FileJson, Upload, X } from "lucide-react";
import type { ChangeEvent, JSX } from "react";

interface PlaylistJsonPickerProps {
  file: File | null;
  disabled?: boolean;
  onChange: (file: File | null) => void;
}

export function PlaylistJsonPicker({
  file,
  disabled = false,
  onChange,
}: PlaylistJsonPickerProps): JSX.Element {
  const handleSelect = (event: ChangeEvent<HTMLInputElement>): void => {
    const picked = event.target.files?.[0] ?? null;
    onChange(picked);
    event.target.value = "";
  };

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-300 flex items-center gap-1.5">
          <FileJson className="h-3.5 w-3.5 text-amber-400" />
          Import Daftar Playlist JSON <span className="text-slate-500">(Opsional)</span>
        </span>
        {file !== null ? (
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              onChange(null);
            }}
            className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-rose-300 cursor-pointer"
          >
            <X className="h-3 w-3" />
            Hapus
          </button>
        ) : (
          <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700 cursor-pointer">
            <Upload className="h-3 w-3 text-amber-400" />
            Pilih JSON
            <input
              type="file"
              accept=".json,application/json"
              disabled={disabled}
              className="hidden"
              onChange={handleSelect}
            />
          </label>
        )}
      </div>
      {file !== null ? (
        <p className="truncate font-mono text-[11px] text-emerald-300">
          {file.name} ({Math.max(1, Math.round(file.size / 1024))} KB)
        </p>
      ) : (
        <p className="text-[11px] text-slate-500">
          Key <code className="text-slate-300">&quot;brief&quot;</code> (<code>.md</code>) otomatis
          dicocokkan ke file <code>.mp3</code> bernama sama. Kosongkan jika ingin acak otomatis.
        </p>
      )}
    </div>
  );
}
