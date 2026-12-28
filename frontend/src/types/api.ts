/**
 * TypeScript DTO contracts synchronized 1:1 with Backend Pydantic v2 schemas.
 */

export interface ApiErrorResponse {
  error_code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface HealthResponse {
  status: "ok";
  app_name: string;
  version: string;
  os_platform: string;
  workspace_ready: boolean;
}

export interface EncoderProbeItem {
  name: string;
  is_gpu: boolean;
  available: boolean;
  detail: string | null;
}

export interface HardwareProbeResponse {
  os_platform: string;
  cpu_cores: number;
  recommended_parallel_renders: number;
  recommended_threads_per_worker: number;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  ffmpeg_path: string | null;
  ffprobe_path: string | null;
  ffmpeg_version: string | null;
  encoders: EncoderProbeItem[];
  available_encoders: string[];
  preferred_encoder: string | null;
  gpu_acceleration_available: boolean;
}

export interface FolderPickRequest {
  title?: string;
  initial_dir?: string | null;
}

export interface FolderPickResponse {
  path: string | null;
  cancelled: boolean;
}

export type VisualMode = "video" | "image";
export type MediaType = "audio" | "video" | "image";
export type AspectRatioMode = "fill_crop" | "fit_blur" | "fit_black";
export type FallbackMode = "black_screen" | "freeze_frame";
export type VideoStrategy = "single_loop" | "mix_all" | "hybrid";
export type ImageDurationMode = "fixed_seconds" | "even_split";
export type OutputFps = 24 | 30 | 60;

export interface AudioConfig {
  crossfade_sec: number;
  target_lufs: number;
  true_peak_dbtp: number;
}

export interface VisualConfig {
  output_width: number;
  output_height: number;
  fps: OutputFps;
  aspect_ratio_mode: AspectRatioMode;
  loop_visual: boolean;
  fallback_mode: FallbackMode;
  video_strategy: VideoStrategy;
  selected_video_id: string | null;
  hybrid_video_ids: string[];
  shuffle_videos: boolean;
  image_duration_mode: ImageDurationMode;
  fixed_image_seconds: number;
  image_crossfade_sec: number;
  ken_burns_enabled: boolean;
}

export interface MediaAssetResponse {
  id: string;
  project_id: string;
  media_type: MediaType;
  file_path: string;
  file_name: string;
  file_hash: string;
  duration_sec: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  has_lufs_cache: boolean;
  scanned_at: string;
}

export interface ProjectCreateRequest {
  name: string;
  source_dir: string;
  output_dir?: string | null;
  visual_mode?: VisualMode;
  audio_config?: AudioConfig;
  visual_config?: VisualConfig;
  active_stack_id?: string | null;
}

export interface ProjectUpdateRequest {
  name?: string;
  source_dir?: string;
  output_dir?: string | null;
  visual_mode?: VisualMode;
  audio_config?: AudioConfig;
  visual_config?: VisualConfig;
  active_stack_id?: string | null;
}

export interface ProjectResponse {
  id: string;
  name: string;
  source_dir: string;
  output_dir: string;
  visual_mode: VisualMode;
  audio_config: AudioConfig;
  visual_config: VisualConfig;
  active_stack_id: string | null;
  audio_count: number;
  visual_count: number;
  variation_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectDetailResponse extends ProjectResponse {
  media_assets: MediaAssetResponse[];
}

export interface ProjectDeleteResponse {
  id: string;
  deleted: boolean;
}

export type GenerationSamplingMode = "sparse" | "dense" | "mixed";

export interface VariationGenerateRequest {
  songs_per_playlist: number;
  variation_count: number;
  seed?: number | null;
}

export interface VariationTrackItem {
  position: number;
  asset_id: string;
  file_name: string | null;
  duration_sec: number | null;
  is_missing: boolean;
}

export interface VariationResponse {
  id: string;
  project_id: string;
  variation_index: number;
  name: string;
  songs_count: number;
  sequence_hash: string;
  estimated_duration_sec: number;
  has_missing_tracks: boolean;
  visual_source_dir: string | null;
  visual_config: VisualConfig | null;
  tracks: VariationTrackItem[];
  created_at: string;
}

export interface VariationVisualUpdateRequest {
  visual_source_dir?: string | null;
  visual_config?: VisualConfig | null;
}

export interface VariationGenerateResponse {
  project_id: string;
  songs_per_playlist: number;
  requested_count: number;
  generated_count: number;
  sampling_mode: GenerationSamplingMode;
  total_capacity: number;
  existing_count_before: number;
  remaining_capacity_after: number;
  variations: VariationResponse[];
}

export interface VariationDeleteResponse {
  project_id: string;
  deleted_ids: string[];
  deleted_count: number;
}

export interface ImportedPlaylistMissingTrack {
  playlist_name: string;
  brief: string;
  expected_file_name: string;
  title: string | null;
}

export interface VariationImportResponse {
  project_id: string;
  imported_count: number;
  skipped_duplicate_count: number;
  skipped_empty_count: number;
  missing_tracks: ImportedPlaylistMissingTrack[];
  variations: VariationResponse[];
}

export interface ProjectScanResponse {
  project_id: string;
  visual_mode: VisualMode;
  source_dir: string;
  audio_assets: MediaAssetResponse[];
  visual_assets: MediaAssetResponse[];
  audio_count: number;
  visual_count: number;
  ignored_files_count: number;
  ignored_opposite_visual_count: number;
  ignored_unsupported_count: number;
  ignored_corrupt_count: number;
  scanned_at: string;
}
