import { AlertTriangle, Music } from "lucide-react";
import type { JSX } from "react";
import type { VariationResponse } from "../types/api";
import { formatDurationLabel } from "../utils/formatters";

interface VariationTracklistProps {
  variation: VariationResponse;
}

export function VariationTracklist({ variation }: VariationTracklistProps): JSX.Element {
  return (
    <div className="border-t border-slate-800 bg-slate-950/70 px-4 py-3">
      {variation.has_missing_tracks && (
        <p className="mb-2 flex items-center gap-1.5 text-[11px] text-amber-300">
          <AlertTriangle className="h-3.5 w-3.5" />
          Sebagian file sudah tidak ada di folder sumber. Variasi ini tidak bisa dirender sampai
          file dikembalikan atau variasi dihapus.
        </p>
      )}
      <ol className="space-y-1">
        {variation.tracks.map((track) => (
          <li
            key={`${variation.id}-${String(track.position)}`}
            className="flex items-center justify-between gap-3 text-xs"
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="w-6 text-right font-mono text-[11px] text-slate-500">
                {track.position}.
              </span>
              <Music
                className={`h-3.5 w-3.5 shrink-0 ${track.is_missing ? "text-rose-400" : "text-emerald-400"}`}
              />
              <span
                className={`truncate ${track.is_missing ? "italic text-rose-300" : "text-slate-200"}`}
              >
                {track.file_name ?? "(file sudah dihapus)"}
              </span>
            </div>
            <span className="shrink-0 font-mono text-[11px] text-slate-400">
              {formatDurationLabel(track.duration_sec)}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-2 truncate font-mono text-[10px] text-slate-600" title={variation.sequence_hash}>
        hash: {variation.sequence_hash}
      </p>
    </div>
  );
}
