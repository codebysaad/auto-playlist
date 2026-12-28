/**
 * Pure presentation formatters for backend-computed media metadata.
 */

export function formatDurationLabel(durationSec: number | null): string {
  if (durationSec === null || !Number.isFinite(durationSec) || durationSec < 0) {
    return "—";
  }
  const totalSeconds = Math.round(durationSec);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;

  const mm = String(minutes).padStart(2, "0");
  const ss = String(seconds).padStart(2, "0");
  if (hours > 0) {
    return `${String(hours).padStart(2, "0")}:${mm}:${ss}`;
  }
  return `${mm}:${ss}`;
}

export function formatResolutionLabel(
  width: number | null,
  height: number | null,
  fps: number | null,
): string {
  if (width === null || height === null || width <= 0 || height <= 0) {
    return "—";
  }
  const dim = `${String(width)}×${String(height)}`;
  if (fps !== null && Number.isFinite(fps) && fps > 0) {
    const roundedFps = Number.isInteger(fps) ? String(fps) : fps.toFixed(2);
    return `${dim} • ${roundedFps} fps`;
  }
  return dim;
}

export function formatTimestampId(isoString: string): string {
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) {
    return isoString;
  }
  return parsed.toLocaleString("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
