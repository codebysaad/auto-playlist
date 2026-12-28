import type {
  ApiErrorResponse,
  FolderPickRequest,
  FolderPickResponse,
  HardwareProbeResponse,
  HealthResponse,
  ProjectCreateRequest,
  ProjectDeleteResponse,
  ProjectDetailResponse,
  ProjectResponse,
  ProjectScanResponse,
  ProjectUpdateRequest,
  VariationDeleteResponse,
  VariationGenerateRequest,
  VariationGenerateResponse,
  VariationImportResponse,
  VariationResponse,
  VariationVisualUpdateRequest,
} from "../types/api";

export class ApiClientError extends Error {
  public readonly statusCode: number;
  public readonly errorCode: string;
  public readonly details: Record<string, unknown>;

  public constructor(statusCode: number, payload: ApiErrorResponse) {
    super(payload.message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
    this.errorCode = payload.error_code;
    this.details = payload.details;
  }
}

function isApiErrorResponse(value: unknown): value is ApiErrorResponse {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const record = value as Record<string, unknown>;
  return (
    typeof record["error_code"] === "string" &&
    typeof record["message"] === "string" &&
    typeof record["details"] === "object" &&
    record["details"] !== null
  );
}

export async function apiRequest<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body !== undefined && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(path, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let parsed: unknown = null;
    try {
      parsed = await response.json();
    } catch {
      parsed = null;
    }

    if (isApiErrorResponse(parsed)) {
      throw new ApiClientError(response.status, parsed);
    }

    throw new ApiClientError(response.status, {
      error_code: `HTTP_${String(response.status)}`,
      message: response.statusText || "Permintaan ke server lokal gagal.",
      details: {},
    });
  }

  return (await response.json()) as T;
}

export async function fetchSystemHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/v1/system/health", {
    method: "GET",
    signal,
  });
}

export async function fetchSystemHardware(
  refresh = false,
  signal?: AbortSignal,
): Promise<HardwareProbeResponse> {
  const query = refresh ? "?refresh=true" : "";
  return apiRequest<HardwareProbeResponse>(`/api/v1/system/hardware${query}`, {
    method: "GET",
    signal,
  });
}

export async function pickLocalFolder(
  payload?: FolderPickRequest,
  signal?: AbortSignal,
): Promise<FolderPickResponse> {
  return apiRequest<FolderPickResponse>("/api/v1/system/pick-folder", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
    signal,
  });
}

export async function listProjects(signal?: AbortSignal): Promise<ProjectResponse[]> {
  return apiRequest<ProjectResponse[]>("/api/v1/projects", {
    method: "GET",
    signal,
  });
}

export async function createProject(
  payload: ProjectCreateRequest,
  signal?: AbortSignal,
): Promise<ProjectDetailResponse> {
  return apiRequest<ProjectDetailResponse>("/api/v1/projects", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function getProjectDetail(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectDetailResponse> {
  return apiRequest<ProjectDetailResponse>(`/api/v1/projects/${encodeURIComponent(projectId)}`, {
    method: "GET",
    signal,
  });
}

export async function updateProject(
  projectId: string,
  payload: ProjectUpdateRequest,
  signal?: AbortSignal,
): Promise<ProjectDetailResponse> {
  return apiRequest<ProjectDetailResponse>(`/api/v1/projects/${encodeURIComponent(projectId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function deleteProject(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectDeleteResponse> {
  return apiRequest<ProjectDeleteResponse>(`/api/v1/projects/${encodeURIComponent(projectId)}`, {
    method: "DELETE",
    signal,
  });
}

function variationsPath(projectId: string): string {
  return `/api/v1/projects/${encodeURIComponent(projectId)}/variations`;
}

export async function generateVariations(
  projectId: string,
  payload: VariationGenerateRequest,
  signal?: AbortSignal,
): Promise<VariationGenerateResponse> {
  return apiRequest<VariationGenerateResponse>(`${variationsPath(projectId)}/generate`, {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function listVariations(
  projectId: string,
  signal?: AbortSignal,
): Promise<VariationResponse[]> {
  return apiRequest<VariationResponse[]>(variationsPath(projectId), {
    method: "GET",
    signal,
  });
}

export async function deleteVariation(
  projectId: string,
  variationId: string,
  signal?: AbortSignal,
): Promise<VariationDeleteResponse> {
  return apiRequest<VariationDeleteResponse>(
    `${variationsPath(projectId)}/${encodeURIComponent(variationId)}`,
    { method: "DELETE", signal },
  );
}

export async function updateVariationVisual(
  projectId: string,
  variationId: string,
  payload: VariationVisualUpdateRequest,
  signal?: AbortSignal,
): Promise<VariationResponse> {
  return apiRequest<VariationResponse>(
    `${variationsPath(projectId)}/${encodeURIComponent(variationId)}/visual`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
      signal,
    },
  );
}

export async function deleteAllVariations(
  projectId: string,
  signal?: AbortSignal,
): Promise<VariationDeleteResponse> {
  return apiRequest<VariationDeleteResponse>(variationsPath(projectId), {
    method: "DELETE",
    signal,
  });
}

export async function importVariationsJson(
  projectId: string,
  file: File,
  signal?: AbortSignal,
): Promise<VariationImportResponse> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<VariationImportResponse>(`${variationsPath(projectId)}/import`, {
    method: "POST",
    body: form,
    signal,
  });
}

export async function scanProjectMedia(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectScanResponse> {
  return apiRequest<ProjectScanResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/scan`,
    {
      method: "POST",
      signal,
    },
  );
}
