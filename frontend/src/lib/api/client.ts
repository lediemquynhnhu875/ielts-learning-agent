import { toApiError } from "./errors";
import type { Exercise, ExerciseAnswers, GenerateRequest, Trace } from "./types";

/** Mọi lời gọi đi qua route trung gian của Next.js (backend không bật CORS). */
const BASE = "/api/backend";

/** Gọi route trung gian; lỗi HTTP và lỗi mạng đổi thành ApiError. Dùng chung cho mọi client API. */
export async function request<T>(path: string, init: RequestInit, fetchImpl: typeof fetch): Promise<T> {
  let response: Response;
  try {
    response = await fetchImpl(`${BASE}${path}`, { ...init, cache: "no-store" });
  } catch {
    throw toApiError(0, null);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw toApiError(response.status, body);
  return body as T;
}

export function createExercise(input: GenerateRequest, fetchImpl: typeof fetch = fetch) {
  return request<Exercise>(
    "/exercises",
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(input) },
    fetchImpl,
  );
}

export function getExercise(id: string, fetchImpl: typeof fetch = fetch) {
  return request<Exercise>(`/exercises/${id}`, { method: "GET" }, fetchImpl);
}

export function getExerciseAnswers(id: string, fetchImpl: typeof fetch = fetch) {
  return request<ExerciseAnswers>(`/exercises/${id}/answers`, { method: "GET" }, fetchImpl);
}

export function getTrace(traceId: string, fetchImpl: typeof fetch = fetch) {
  return request<Trace>(`/traces/${traceId}`, { method: "GET" }, fetchImpl);
}
