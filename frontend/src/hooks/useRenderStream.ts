import { useEffect, useState } from "react";
import type { RenderJobResponse } from "../types/render";

export interface RenderTelemetryEvent {
  event: "job_update" | "worker_telemetry" | "job_completed" | "job_failed";
  payload: Partial<RenderJobResponse> & { id: string };
}

export function useRenderStream(
  onEvent: (evt: RenderTelemetryEvent) => void,
  enabled = true,
): { connected: boolean } {
  const [connected, setConnected] = useState<boolean>(false);

  useEffect(() => {
    if (!enabled) {
      setConnected(false);
      return;
    }

    const source = new EventSource("/api/v1/events/render-stream");
    const eventNames: Array<RenderTelemetryEvent["event"]> = [
      "job_update",
      "worker_telemetry",
      "job_completed",
      "job_failed",
    ];

    const listeners: Array<{ name: string; fn: (e: Event) => void }> = [];

    source.onopen = () => {
      setConnected(true);
    };
    source.onerror = () => {
      setConnected(false);
    };

    for (const name of eventNames) {
      const fn = (raw: Event): void => {
        const msg = raw as MessageEvent<string>;
        try {
          const parsed = JSON.parse(msg.data) as Partial<RenderJobResponse> & { id?: string };
          if (typeof parsed.id === "string") {
            onEvent({ event: name, payload: { ...parsed, id: parsed.id } });
          }
        } catch {
          // Ignore malformed keepalive or partial chunk safely.
        }
      };
      source.addEventListener(name, fn);
      listeners.push({ name, fn });
    }

    return () => {
      for (const item of listeners) {
        source.removeEventListener(item.name, item.fn);
      }
      source.close();
      setConnected(false);
    };
  }, [enabled, onEvent]);

  return { connected };
}
