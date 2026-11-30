import { request } from "@/lib/api/client";
import type { Exercise, ExerciseAnswers, ExerciseList, ExerciseListParams, GenerateRequest, Trace } from "@/features/exercise-bank/types";

export function createExercise(input: GenerateRequest, fetchImpl: typeof fetch = fetch) {
  return request<Exercise>(
    "/exercises",
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(input) },
    fetchImpl,
  );
}

/** Liệt kê bài Reading/Listening đã kiểm chứng, mới nhất trước. Tham số trống thì không gửi. */
export function listExercises({ skill, q, limit, offset }: ExerciseListParams, fetchImpl: typeof fetch = fetch) {
  const search = new URLSearchParams();
  if (skill) search.set("skill", skill);
  if (q?.trim()) search.set("q", q.trim());
  search.set("limit", String(limit));
  search.set("offset", String(offset));
  return request<ExerciseList>(`/exercises?${search}`, { method: "GET" }, fetchImpl);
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
