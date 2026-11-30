import { request } from "@/lib/api/client";
import { isUuid } from "@/lib/backend/proxy-rules";

export type SpeakingPart = "part1" | "part2" | "part3";
export type SpeakingAction = "pause" | "resume" | "prepare" | "speak" | "use_voice";

export type SpeakingSnapshot = {
  session: {
    uc09_mock_session_id: string;
    topic_id: string;
    status: "in_progress" | "paused" | "finished";
    part: SpeakingPart;
    mode: "voice" | "text";
    phase: "ready" | "preparing" | "speaking" | null;
    elapsed_seconds: number;
    part_time_left: number | null;
    phase_deadline: number | null;
    current_question: {
      question_id: string;
      text: string;
      kind: string;
      points?: string[];
      explain?: string;
    } | null;
    speaking_turns: unknown[];
    turn_limit: number;
    notice?: string;
    save_audio: boolean;
    version: number;
  };
  capabilities: { stt_ready: boolean; pronunciation: { configured: boolean } };
};

export function linkedSpeakingId(url: string | null | undefined) {
  if (!url) return null;
  try {
    const id = new URL(url).searchParams.get("uc09_session");
    return id && isUuid(id) ? id : null;
  } catch {
    return null;
  }
}

const path = (id: string) => `/speaking/sessions/${id}`;
const postJson = (body: object): RequestInit => ({
  method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
});

export function loadSpeaking(id: string, signal?: AbortSignal) {
  return request<SpeakingSnapshot>(path(id), { signal }, fetch);
}

export function loadSpeakingTopics(signal: AbortSignal) {
  return request<{ cards: { id: string; title: string }[] }>("/speaking/cue-cards", { signal }, fetch);
}

export function setSpeakingConsent(id: string, saveAudio: boolean) {
  return request<SpeakingSnapshot>(`${path(id)}/audio-consent`, postJson({ save_audio: saveAudio }), fetch);
}

export function actOnSpeaking(id: string, action: SpeakingAction, version: number) {
  return request<SpeakingSnapshot>(`${path(id)}/actions`, postJson({ action, version }), fetch);
}

export function submitSpeakingAudio(id: string, body: FormData) {
  return request<SpeakingSnapshot>(`${path(id)}/voice`, { method: "POST", body }, fetch);
}
