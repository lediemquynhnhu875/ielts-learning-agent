import type { AttemptExercise } from "@/features/practice/api";
import { BASE, request } from "@/lib/api/client";
import { toApiError } from "@/lib/api/errors";
import { storageGet, storageSet } from "@/lib/storage";

export type ExamSkill = "listening" | "reading" | "writing" | "speaking";
export type WrittenSkill = Exclude<ExamSkill, "speaking">;
export type SectionStatus = "ready" | "locked" | "active" | "paused" | "submitted" | "unavailable";
export type Exam = { id: string; title: string; lrw_ready: boolean; speaking_ready: boolean };
export type WritingTask = { id: string; title: string; prompt: string; task: "task1" | "task2"; image_url?: string };
export type SectionResult = { band: number | null; raw_score?: number; total_questions?: number };
export type ExamProgress = { answers: Record<string, string>; part: number; question: string | null; audio_offset: number; audio_index?: number };
export type ExamSection<T> = ExamProgress & {
  status: SectionStatus;
  grading: "pending" | "graded" | null;
  remaining_seconds: number;
  audio_part: number;
  content?: T[];
  result?: SectionResult;
};
export type ExamSession = {
  id: string;
  exam_id: string;
  title: string;
  current_skill: ExamSkill | null;
  sections: {
    listening: ExamSection<AttemptExercise>;
    reading: ExamSection<AttemptExercise>;
    writing: ExamSection<WritingTask>;
    speaking: ExamSection<never>;
  };
  overall_band: number | null;
  speaking_url?: string | null;
};
export type ExamCredentials = { id: string; token: string };

const catalogPath = "/mock-exams";
const credentialsKey = (id: string) => `mock-exam-session:${id}`;
const sessionPath = (id: string) => `${catalogPath}/sessions/${id}`;

export function getCredentials(id: string): ExamCredentials | null {
  const stored = storageGet(credentialsKey(id));
  if (!stored) return null;
  try {
    const value = JSON.parse(stored) as Partial<ExamCredentials> | null;
    return value && typeof value.id === "string" && typeof value.token === "string"
      ? { id: value.id, token: value.token }
      : null;
  } catch {
    return null;
  }
}

export function saveCredentials(examId: string, credentials: ExamCredentials) {
  const value = JSON.stringify(credentials);
  storageSet(credentialsKey(examId), value);
  storageSet(credentialsKey(credentials.id), value);
}

export function listMockExams(signal?: AbortSignal) {
  return request<{ exams: Exam[] }>(catalogPath, { method: "GET", signal }, fetch);
}

export function createMockSession(examId: string) {
  return request<ExamSession & { session_token: string }>(`${catalogPath}/${examId}/sessions`, { method: "POST" }, fetch);
}

function call<T>(session: ExamCredentials, action: string, method: string, body?: unknown, signal?: AbortSignal) {
  return request<T>(`${sessionPath(session.id)}${action}`, {
    method,
    headers: {
      "x-mock-session-token": session.token,
      ...(body === undefined ? {} : { "content-type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  }, fetch);
}

export const getMockSession = (session: ExamCredentials, signal?: AbortSignal) => call<ExamSession>(session, "", "GET", undefined, signal);
export const startExamSection = (session: ExamCredentials, skill: ExamSkill) => call<ExamSession>(session, "/start", "POST", { skill });
export const checkpointExamSection = (session: ExamCredentials, skill: WrittenSkill, progress: ExamProgress) =>
  call<ExamSession>(session, "/checkpoint", "PATCH", { ...progress, skill });
export const pauseExamSection = (session: ExamCredentials, skill: WrittenSkill, progress: ExamProgress) =>
  call<ExamSession>(session, "/pause", "POST", { ...progress, skill });
export const submitExamSection = (session: ExamCredentials, skill: WrittenSkill, progress: ExamProgress) =>
  call<ExamSession>(session, "/submit", "POST", { ...progress, skill, confirmed: true });
export const callExamAssistant = (session: ExamCredentials, message: string) =>
  call<{ reply: string; compacted: boolean }>(session, "/assistant", "POST", { message });
export const syncSpeaking = (session: ExamCredentials) => call<ExamSession>(session, "/speaking/sync", "POST");
export const completeAudioPart = (session: ExamCredentials, part: number) =>
  call<ExamSession>(session, `/audio/${part}/complete`, "POST");

export async function getExamAudio(session: ExamCredentials, part: number, signal: AbortSignal): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${sessionPath(session.id)}/audio/${part}`, {
      headers: { "x-mock-session-token": session.token },
      cache: "no-store",
      signal,
    });
  } catch {
    throw toApiError(0, null);
  }
  if (!response.ok) throw toApiError(response.status, await response.json().catch(() => null));
  return response.blob();
}
