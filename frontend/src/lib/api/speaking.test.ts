import { describe, expect, it } from "vitest";
import { assessSpeaking, speakingAction, startSpeaking, submitSpeaking, validateSpeakingAudio, type SpeakingSnapshot } from "./speaking";

function api(status = 200) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetchImpl = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return new Response(JSON.stringify(status === 200 ? {} : { detail: "Phiên đã thay đổi; hãy tải lại." }), { status });
  }) as typeof fetch;
  return { calls, fetchImpl };
}
const snapshot = { session: { id: "session", version: 7, current_question: { question_id: "question", id: "asked-question" } } } as SpeakingSnapshot;

describe("Speaking API contracts", () => {
  it("uses practice for text and disables audio retention", async () => {
    const test = api();
    await startSpeaking("part2-skill", "text", true, test.fetchImpl);
    expect(test.calls[0].url).toBe("/api/backend/speaking/sessions");
    expect(JSON.parse(String(test.calls[0].init.body))).toEqual({ topic_id: "part2-skill", mode: "text", kind: "practice", save_audio: false });
  });
  it("uses a voice-only mock session with explicit retention choice", async () => {
    const test = api();
    await startSpeaking("part2-place", "voice", true, test.fetchImpl);
    expect(JSON.parse(String(test.calls[0].init.body))).toMatchObject({ kind: "mock", save_audio: true });
  });
  it("sends server version and retains request ID when the caller retries", async () => {
    const test = api();
    await submitSpeaking(snapshot, "My answer.", "retry-safe-id", false, test.fetchImpl);
    await submitSpeaking(snapshot, "My answer.", "retry-safe-id", false, test.fetchImpl);
    expect(test.calls.map((call) => JSON.parse(String(call.init.body)))).toEqual(Array(2).fill({ question_id: "question", version: 7, request_id: "retry-safe-id", text: "My answer." }));
  });
  it("uploads the file and Azure consent without setting a multipart boundary manually", async () => {
    const test = api();
    await submitSpeaking(snapshot, new File(["audio"], "answer.webm"), "voice-id", true, test.fetchImpl);
    const { init } = test.calls[0];
    expect(init.headers).toBeUndefined();
    const body = init.body as FormData;
    expect(body.get("question_id")).toBe("question");
    expect(body.get("version")).toBe("7");
    expect(body.get("pronunciation_consent")).toBe("true");
    expect(body.get("audio")).toBeInstanceOf(File);
  });
  it("sends the version on pause/resume and preserves conflict errors", async () => {
    const test = api(409);
    await expect(speakingAction(snapshot, "resume", test.fetchImpl)).rejects.toMatchObject({ status: 409, message: "Phiên đã thay đổi; hãy tải lại." });
    expect(JSON.parse(String(test.calls[0].init.body))).toEqual({ action: "resume", version: 7 });
  });
  it("never forces a regrade for a learner", async () => {
    const test = api();
    await assessSpeaking("session", test.fetchImpl);
    expect(JSON.parse(String(test.calls[0].init.body))).toEqual({});
  });
  it("rejects empty, oversized and unsupported audio before upload", () => {
    expect(validateSpeakingAudio(new File([], "empty.wav"))).toContain("trống");
    expect(validateSpeakingAudio(new File(["text"], "fake.txt"))).toContain("Chọn file");
    expect(validateSpeakingAudio({ name: "large.wav", size: 24 * 1024 * 1024 + 1 } as File)).toContain("24 MB");
    expect(validateSpeakingAudio(new File(["audio"], "recording.M4A"))).toBeNull();
  });
});
