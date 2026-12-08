/**
 * Server-side bridge between Next.js `/api/prediction/*` route handlers and the
 * durable FastAPI `/api/v1/prediction/*` endpoints (ADR-0002, ADR-0004).
 *
 * Forwards the caller's first-party `cookie` / `authorization` headers so FastAPI
 * enforces JWT auth, per-user DB rate limiting, durable PostgreSQL job state, and
 * user-scoped Supabase Private Storage (with local dev fallback).
 */

import type { MilestoneDay } from "./prediction-storage";

export interface BackendPredictionProgress {
  current: number;
  total: number;
  percent: number;
  stageMessage: string;
}

export interface BackendPredictionError {
  code: string;
  message: string;
  isSafetyFilter: boolean;
}

export interface BackendPredictionJob {
  jobId: string;
  cacheKey: string;
  status: "queued" | "running" | "done" | "failed";
  progress: BackendPredictionProgress;
  detectedGender: "male" | "female" | "uncertain";
  genderMismatchWarning?: string | null;
  completedDays: MilestoneDay[];
  completedMilestones: Record<string, string>;
  error?: BackendPredictionError | null;
  cached: boolean;
  updatedAt: number;
}

export type BackendResult<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; retryAfter?: string | null; detail?: string };

export function backendBaseUrl(): string {
  return (process.env.BACKEND_URL || "http://localhost:8000").replace(/\/$/, "");
}

export function extractAuthHeaders(headers: Headers): Record<string, string> {
  const out: Record<string, string> = {};
  const cookie = headers.get("cookie");
  if (cookie) out.cookie = cookie;
  const auth = headers.get("authorization");
  if (auth) out.authorization = auth;
  return out;
}

async function parseErrorDetail(res: Response): Promise<string | undefined> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
  } catch {
    // non-JSON upstream error
  }
  return undefined;
}

export async function createBackendJob(
  authHeaders: Record<string, string>,
  payload: {
    cacheKey: string;
    detectedGender?: "male" | "female" | "uncertain";
    genderMismatchWarning?: string | null;
  },
  fetchImpl: typeof fetch = fetch
): Promise<BackendResult<BackendPredictionJob>> {
  const res = await fetchImpl(`${backendBaseUrl()}/api/v1/prediction/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  if (!res.ok) {
    return {
      ok: false,
      status: res.status,
      retryAfter: res.headers.get("retry-after"),
      detail: await parseErrorDetail(res),
    };
  }
  return { ok: true, status: res.status, data: (await res.json()) as BackendPredictionJob };
}

export async function getBackendJob(
  authHeaders: Record<string, string>,
  jobId: string,
  fetchImpl: typeof fetch = fetch
): Promise<BackendResult<BackendPredictionJob>> {
  const res = await fetchImpl(`${backendBaseUrl()}/api/v1/prediction/jobs/${encodeURIComponent(jobId)}`, {
    method: "GET",
    headers: authHeaders,
    cache: "no-store",
  });
  if (!res.ok) {
    return { ok: false, status: res.status, detail: await parseErrorDetail(res) };
  }
  return { ok: true, status: res.status, data: (await res.json()) as BackendPredictionJob };
}

export async function updateBackendJob(
  authHeaders: Record<string, string>,
  jobId: string,
  patch: {
    status?: "queued" | "running" | "done" | "failed";
    progress?: BackendPredictionProgress;
    detectedGender?: "male" | "female" | "uncertain";
    genderMismatchWarning?: string | null;
    completedDays?: MilestoneDay[];
    error?: BackendPredictionError | null;
  },
  fetchImpl: typeof fetch = fetch
): Promise<BackendResult<BackendPredictionJob>> {
  const res = await fetchImpl(`${backendBaseUrl()}/api/v1/prediction/jobs/${encodeURIComponent(jobId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders },
    body: JSON.stringify(patch),
    cache: "no-store",
  });
  if (!res.ok) {
    return { ok: false, status: res.status, detail: await parseErrorDetail(res) };
  }
  return { ok: true, status: res.status, data: (await res.json()) as BackendPredictionJob };
}

export async function deleteBackendJob(
  authHeaders: Record<string, string>,
  jobId: string,
  fetchImpl: typeof fetch = fetch
): Promise<BackendResult<null>> {
  const res = await fetchImpl(`${backendBaseUrl()}/api/v1/prediction/jobs/${encodeURIComponent(jobId)}`, {
    method: "DELETE",
    headers: authHeaders,
    cache: "no-store",
  });
  if (!res.ok) {
    return { ok: false, status: res.status, detail: await parseErrorDetail(res) };
  }
  return { ok: true, status: res.status, data: null };
}

export async function uploadBackendMilestoneImage(
  authHeaders: Record<string, string>,
  cacheKey: string,
  day: MilestoneDay,
  dataUrl: string,
  fetchImpl: typeof fetch = fetch
): Promise<BackendResult<null>> {
  const match = /^data:(image\/(?:jpeg|jpg|png|webp));base64,([\s\S]+)$/i.exec(dataUrl);
  if (!match) {
    return { ok: false, status: 400, detail: "Unsupported image MIME type" };
  }
  const bytes = Buffer.from(match[2], "base64");
  const res = await fetchImpl(
    `${backendBaseUrl()}/api/v1/prediction/images/${encodeURIComponent(cacheKey)}/${day}`,
    {
      method: "PUT",
      headers: { "Content-Type": match[1], ...authHeaders },
      body: bytes,
      cache: "no-store",
    }
  );
  if (!res.ok) {
    return { ok: false, status: res.status, detail: await parseErrorDetail(res) };
  }
  return { ok: true, status: res.status, data: null };
}

export function publicJobPayload(job: BackendPredictionJob) {
  return {
    jobId: job.jobId,
    status: job.status,
    progress: job.progress,
    detectedGender: job.detectedGender,
    genderMismatchWarning: job.genderMismatchWarning ?? undefined,
    completedMilestones: job.completedMilestones,
    error: job.error ?? undefined,
    cached: job.cached,
    updatedAt: job.updatedAt,
  };
}
