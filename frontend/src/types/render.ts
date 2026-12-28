/**
 * TypeScript DTO contracts for Render validation, parallel worker jobs, SSE, and Preview.
 */

import type { FallbackMode } from "./api";

export type RenderJobStatus =
  | "queued"
  | "preparing"
  | "rendering"
  | "completed"
  | "failed"
  | "cancelled"
  | "interrupted";

export interface RenderValidateIssue {
  variation_id: string;
  variation_name: string;
  error_code: string;
  message: string;
  audio_duration_sec: number;
  visual_cycle_duration_sec: number;
  shortfall_sec: number;
}

export interface RenderValidateResponse {
  ok: boolean;
  error_code: string | null;
  message: string;
  issues: RenderValidateIssue[];
}

export interface RenderStartRequest {
  project_id: string;
  variation_ids: string[];
  max_parallel_renders: number;
  threads_per_worker: number;
  use_gpu: boolean;
  preferred_encoder?: string | null;
  force_continue?: boolean;
  fallback_mode?: FallbackMode | null;
}

export interface RenderJobResponse {
  id: string;
  project_id: string;
  variation_id: string;
  variation_name: string | null;
  status: RenderJobStatus;
  progress_pct: number;
  current_fps: number | null;
  eta_sec: number | null;
  encoder_used: string | null;
  force_fallback_mode: FallbackMode | null;
  output_video_path: string | null;
  output_txt_path: string | null;
  output_json_path: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface PreviewRequest {
  variation_id: string;
  start_sec: number;
  duration_sec: number;
  resolution: "480p" | "720p";
  stack_id?: string | null;
}

export interface PreviewResponse {
  clip_id: string;
  url: string;
  duration_sec: number;
  width: number;
  height: number;
  encoder_used: string;
}
