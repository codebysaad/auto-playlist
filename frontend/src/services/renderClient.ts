import { apiRequest } from "./apiClient";
import type {
  PreviewRequest,
  PreviewResponse,
  RenderJobResponse,
  RenderStartRequest,
  RenderValidateResponse,
} from "../types/render";

export async function generatePreviewClip(
  projectId: string,
  payload: PreviewRequest,
  signal?: AbortSignal,
): Promise<PreviewResponse> {
  return apiRequest<PreviewResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/preview`,
    { method: "POST", body: JSON.stringify(payload), signal },
  );
}

export async function validateRenderBatch(
  projectId: string,
  variationIds: string[],
): Promise<RenderValidateResponse> {
  return apiRequest<RenderValidateResponse>("/api/v1/render/validate", {
    method: "POST",
    body: JSON.stringify({ project_id: projectId, variation_ids: variationIds }),
  });
}

export async function startRenderBatch(
  payload: RenderStartRequest,
): Promise<RenderJobResponse[]> {
  return apiRequest<RenderJobResponse[]>("/api/v1/render/start", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listRenderJobs(
  projectId?: string,
  signal?: AbortSignal,
): Promise<RenderJobResponse[]> {
  const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  return apiRequest<RenderJobResponse[]>(`/api/v1/render/jobs${query}`, {
    method: "GET",
    signal,
  });
}

export async function cancelRenderJob(jobId: string): Promise<void> {
  await apiRequest<{ id: string; cancelled: boolean }>(
    `/api/v1/render/jobs/${encodeURIComponent(jobId)}/cancel`,
    { method: "POST" },
  );
}

export async function retryRenderJob(jobId: string): Promise<RenderJobResponse> {
  return apiRequest<RenderJobResponse>(
    `/api/v1/render/jobs/${encodeURIComponent(jobId)}/retry`,
    { method: "POST" },
  );
}
