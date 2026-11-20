import { request } from "./client";

export type SpeakingEvidence = { answer_id: string; quote: string; start_char: number; end_char: number };
export type SpeakingAssessment = {
  status: string;
  overall_band: number | null;
  grading_errors?: string[];
  criteria: {
    criterion: string;
    band: number | null;
    comment: string;
    status: string;
    grader_bands?: { A?: number | null; B?: number | null };
    descriptor_refs?: string[];
    evidence: SpeakingEvidence[];
  }[];
};
export type SpeakingSnapshot = {
  session: {
    id: string;
    mode: "voice" | "text";
    topic_id: string;
    status: "in_progress" | "paused" | "finished";
    version: number;
    part: string;
    phase: string;
    part_time_left: number | null;
    elapsed_seconds: number;
    notice?: string;
    save_audio: boolean;
    current_question: { id: string; question_id: string; text: string; kind: string; points?: string[]; explain?: string } | null;
    assessment: SpeakingAssessment | null;
  };
  answers: { id: string; response: string; question: { text: string }; audio_uri?: string | null }[];
  capabilities: { stt_ready: boolean; grading_ready: boolean; pronunciation?: { configured: boolean } };
};

const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

export function startSpeaking(topic: string, mode: "voice" | "text", saveAudio: boolean, fetchImpl: typeof fetch = fetch) {
  return request<SpeakingSnapshot>("/speaking/sessions", json({ topic_id: topic, mode, kind: mode === "voice" ? "mock" : "practice", save_audio: mode === "voice" && saveAudio }), fetchImpl);
}

export function getSpeaking(id: string, fetchImpl: typeof fetch = fetch) {
  return request<SpeakingSnapshot>(`/speaking/sessions/${id}`, { method: "GET" }, fetchImpl);
}

export function speakingAction(snapshot: SpeakingSnapshot, action: "pause" | "resume" | "prepare" | "speak", fetchImpl: typeof fetch = fetch) {
  return request<SpeakingSnapshot>(`/speaking/sessions/${snapshot.session.id}/actions`, json({ action, version: snapshot.session.version }), fetchImpl);
}

export function submitSpeaking(snapshot: SpeakingSnapshot, input: string | File, requestId: string, pronunciationConsent: boolean, fetchImpl: typeof fetch = fetch) {
  const question = snapshot.session.current_question;
  if (!question) throw new Error("Phiên không có câu hỏi đang mở.");
  const common = { question_id: question.question_id, version: snapshot.session.version, request_id: requestId };
  if (typeof input === "string") return request<SpeakingSnapshot>(`/speaking/sessions/${snapshot.session.id}/text`, json({ ...common, text: input }), fetchImpl);
  const form = new FormData();
  for (const [key, value] of Object.entries(common)) form.set(key, String(value));
  form.set("audio", input);
  form.set("pronunciation_consent", String(pronunciationConsent));
  return request<SpeakingSnapshot>(`/speaking/sessions/${snapshot.session.id}/voice`, { method: "POST", body: form }, fetchImpl);
}

export function assessSpeaking(id: string, fetchImpl: typeof fetch = fetch) {
  // No force/regrade control for learners; backend returns an existing run when present.
  return request<{ assessment: SpeakingAssessment; retryable?: boolean }>(`/speaking/sessions/${id}/assessment`, json({}), fetchImpl);
}

export function validateSpeakingAudio(file: File): string | null {
  if (!file.size) return "File audio trống.";
  if (file.size > 24 * 1024 * 1024) return "File quá lớn. Giới hạn audio là 24 MB.";
  if (!/\.(wav|m4a|mp4|webm|mp3|ogg|flac)$/i.test(file.name)) return "Chọn file wav, m4a, mp4, webm, mp3, ogg hoặc flac.";
  return null;
}
