/**
 * Danh sách endpoint backend mà route trung gian `/api/backend/...` được phép chuyển tiếp.
 * Các nhóm endpoint trên server chung:
 * - `exercises`, `traces`, `attempts`, `mock-exams`: UC-04/UC-09 (docs/uc04.md, docs/reading-listening-practice.md), cổng 8000;
 *   kèm lượt người nói và audio đã kiểm chứng của bài Listening (docs/listening-speaker-turns.md, docs/listening-azure-speech.md).
 * - `speaking/...`: Speaking trên cùng server (`/api/exam/...`), có thể cấu hình địa chỉ riêng.
 * - `writing/...`: Writing trên cùng server, có thể cấu hình địa chỉ riêng.
 * - `demo/...`: dữ liệu sinh giả lập trong schema `synthetic_demo` (GET, và PATCH hồ sơ từ Cài đặt), cũng ở cổng 8000.
 * Mọi đường dẫn khác bị từ chối. `id` phải là UUID (backend cũng khai báo kiểu UUID), chặn chèn đường dẫn.
 *
 * Không mở: `teacher-review` của Speaking (backend không kiểm quyền) và các endpoint không có màn nhận
 * trong tài liệu (tra rubric, transcribe, samples, weakness-profile, attempt-audio, database-schema).
 */

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const isUuid = (value: string) => UUID.test(value);

export type BackendTarget = "exercises" | "speaking" | "writing";

/**
 * Cách xử lý body của request:
 * - `none`: không có body.
 * - `json`: chuyển nguyên chuỗi JSON.
 * - `multipart`: chuyển nguyên luồng byte và content-type (có boundary), dùng cho gửi audio.
 * - `writing-assess`: JSON mà route trung gian tự đặt lại `mode` (xem forward.ts).
 */
export type BodyKind = "none" | "json" | "multipart" | "writing-assess";

export type BackendRoute = { target: BackendTarget; path: string; body: BodyKind };

const route = (target: BackendTarget, path: string, body: BodyKind): BackendRoute => ({ target, path, body });

function resolveExercises(method: string, segments: string[]): BackendRoute | null {
  const [resource, id, sub, leaf, ...rest] = segments;
  if (rest.length > 0) return null;
  // Đường dẫn bốn đoạn duy nhất được mở: GET exercises/{id}/audio/timings.
  const timings = method === "GET" && resource === "exercises" && sub === "audio" && leaf === "timings";
  if (leaf !== undefined && !timings) return null;

  if (method === "POST" && resource === "exercises" && id === undefined) return route("exercises", "/api/exercises", "json");
  if (method === "GET" && resource === "exercises" && id === undefined) return route("exercises", "/api/exercises", "none");
  if (id === undefined || !UUID.test(id)) return null;

  // Lượt làm Reading/Listening (docs/reading-listening-practice.md).
  if (method === "POST" && resource === "exercises" && sub === "attempts") {
    return route("exercises", `/api/exercises/${id}/attempts`, "none");
  }
  if (resource === "attempts") {
    if (method === "GET" && sub === undefined) return route("exercises", `/api/attempts/${id}`, "none");
    if (method === "PATCH" && sub === "answers") return route("exercises", `/api/attempts/${id}/answers`, "json");
    if (method === "POST" && sub === "submit") return route("exercises", `/api/attempts/${id}/submit`, "json");
    return null;
  }
  if (method !== "GET") return null;

  if (resource === "exercises" && sub === undefined) return route("exercises", `/api/exercises/${id}`, "none");
  if (resource === "exercises" && sub === "answers") return route("exercises", `/api/exercises/${id}/answers`, "none");
  // Listening: chỉ mở các route GET. Các POST tạo/kiểm chứng audio là API biên soạn, cố ý không mở.
  if (resource === "exercises" && sub === "listening-turns") return route("exercises", `/api/exercises/${id}/listening-turns`, "none");
  if (timings) return route("exercises", `/api/exercises/${id}/audio/timings`, "none");
  if (resource === "exercises" && sub === "audio") return route("exercises", `/api/exercises/${id}/audio`, "none");
  if (resource === "traces" && sub === undefined) return route("exercises", `/api/traces/${id}`, "none");
  return null;
}

const LEARNER_ID = /^[A-Za-z0-9_-]{1,40}$/;
const ANSWER_ID = /^[1-9][0-9]{0,9}$/;

/**
 * `segments` đã bỏ tiền tố `demo`. Đọc hồ sơ người học và bài làm sinh giả lập;
 * ghi duy nhất mục tiêu và lịch học từ màn Cài đặt (PATCH learners/{id}/profile).
 */
function resolveDemo(method: string, segments: string[]): BackendRoute | null {
  const [resource, id, sub, ...rest] = segments;
  if (rest.length > 0) return null;
  if (method === "PATCH" && resource === "learners" && id !== undefined && LEARNER_ID.test(id) && sub === "profile") {
    return route("exercises", `/api/demo/learners/${id}/profile`, "json");
  }
  if (method !== "GET" || sub !== undefined) return null;
  if (resource === "stats") return id === undefined ? route("exercises", "/api/demo/stats", "none") : null;
  if (resource === "learners") {
    if (id === undefined) return route("exercises", "/api/demo/learners", "none");
    return LEARNER_ID.test(id) ? route("exercises", `/api/demo/learners/${id}`, "none") : null;
  }
  if (resource === "answers") {
    if (id === undefined) return route("exercises", "/api/demo/answers", "none");
    return ANSWER_ID.test(id) ? route("exercises", `/api/demo/answers/${id}`, "none") : null;
  }
  return null;
}

function resolveMockExam(method: string, segments: string[]): BackendRoute | null {
  const [resource, id, action, part, leaf, ...rest] = segments;
  if (!resource) return method === "GET" ? route("exercises", "/api/mock-exams", "none") : null;
  if (isUuid(resource) && id === "sessions" && segments.length === 2) {
    return method === "POST" ? route("exercises", `/api/mock-exams/${resource}/sessions`, "none") : null;
  }
  if (resource !== "sessions" || !id || !isUuid(id) || rest.length > 0) return null;
  const base = `/api/mock-exams/sessions/${id}`;
  if (!action) return method === "GET" ? route("exercises", base, "none") : null;
  if (action === "audio" && part && /^[0-3]$/.test(part)) {
    if (method === "GET" && leaf === undefined) return route("exercises", `${base}/audio/${part}`, "none");
    if (method === "POST" && leaf === "complete") return route("exercises", `${base}/audio/${part}/complete`, "none");
  }
  if (action === "speaking" && part === "sync" && leaf === undefined && method === "POST") {
    return route("exercises", `${base}/speaking/sync`, "none");
  }
  if (part !== undefined) return null;
  if (action === "checkpoint" && method === "PATCH") return route("exercises", `${base}/checkpoint`, "json");
  if (method === "POST" && ["start", "pause", "submit", "assistant"].includes(action)) {
    return route("exercises", `${base}/${action}`, "json");
  }
  return null;
}

/** `segments` đã bỏ tiền tố `speaking`. */
function resolveSpeaking(method: string, segments: string[]): BackendRoute | null {
  const [first, id, action, answerId, ...rest] = segments;
  if (rest.length > 0) return null;

  if (first === "cue-cards" && segments.length === 1) {
    return method === "GET" ? route("speaking", "/api/cue-cards", "none") : null;
  }
  if (first === "capabilities" && segments.length === 1) {
    return method === "GET" ? route("speaking", "/api/exam/capabilities", "none") : null;
  }
  if (first !== "sessions") return null;

  if (id === undefined) return method === "POST" ? route("speaking", "/api/exam/sessions", "json") : null;
  if (!UUID.test(id)) return null;
  const base = `/api/exam/sessions/${id}`;

  if (action === undefined) return method === "GET" ? route("speaking", base, "none") : null;
  if (action === "audio") {
    return method === "GET" && answerId !== undefined && UUID.test(answerId)
      ? route("speaking", `${base}/audio/${answerId}`, "none")
      : null;
  }
  if (answerId !== undefined) return null;

  if (method === "POST") {
    if (["actions", "audio-consent", "text", "assessment"].includes(action)) return route("speaking", `${base}/${action}`, "json");
    if (action === "voice") return route("speaking", `${base}/voice`, "multipart");
  }
  if (method === "GET" && action === "export") return route("speaking", `${base}/export`, "none");
  return null;
}

/** `segments` đã bỏ tiền tố `writing`. */
function resolveWriting(method: string, segments: string[]): BackendRoute | null {
  if (segments.length !== 1) return null;
  if (method === "GET" && segments[0] === "status") return route("writing", "/api/status", "none");
  if (method === "POST" && segments[0] === "assess") return route("writing", "/api/assess", "writing-assess");
  return null;
}

/** Trả về backend, đường dẫn thật và cách xử lý body, hoặc `null` nếu không được phép. */
export function resolveBackendRoute(method: string, segments: string[]): BackendRoute | null {
  const [prefix, ...rest] = segments;
  if (prefix === "speaking") return resolveSpeaking(method, rest);
  if (prefix === "writing") return resolveWriting(method, rest);
  if (prefix === "mock-exams") return resolveMockExam(method, rest);
  if (prefix === "demo") return resolveDemo(method, rest);
  return resolveExercises(method, segments);
}
