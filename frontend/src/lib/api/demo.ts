import { request } from "./client";

/**
 * Dữ liệu sinh giả lập trong PostgreSQL (schema `synthetic_demo`, nhập bằng scripts/import_synthetic.py),
 * đọc qua `GET /api/demo/...` của backend 8000. Chỉ đọc. Band trong dữ liệu là band kịch bản nhắm tới
 * và band do một model độc lập ước lượng; không phải điểm chuẩn của giáo viên (quy định 1.5.3).
 */

export type DemoSkill = "reading" | "listening" | "writing" | "speaking";

export type DemoErrorSummary = {
  code: string;
  skill: "writing" | "speaking";
  criterion: string | null;
  count: number;
  example: { answer_id: number; snippet: string } | null;
};

export type DemoAnswerSummary = {
  answer_id: number;
  skill: "writing" | "speaking";
  task_type: string | null;
  task_subtype: string | null;
  task_id: string | null;
  learner_id: string | null;
  target_band: number | null;
  estimated_band: number | null;
  band_drift: number | null;
  validation_status: string | null;
  review_required: boolean;
  word_count: number | null;
  error_count: number;
  split: string | null;
};

export type DemoCriterion = {
  code: string;
  name: string;
  profile_band: number | null;
  model_band: number | null;
  model_rationale: string;
  disputed: boolean;
  evidence: string[];
};

export type DemoError = { code: string; snippet: string; part_id: string | null; verified: boolean; criterion: string | null };

export type DemoAnswer = DemoAnswerSummary & {
  text: string;
  parts: { id: string; text: string }[];
  errors: DemoError[];
  criteria: DemoCriterion[];
  max_band_drift: number | null;
  evaluator_model: string | null;
  generator_model: string | null;
};

export type DemoLearnerSummary = {
  learner_id: string;
  overall_band: number | null;
  bands: Partial<Record<DemoSkill, number | null>>;
  target_band: number | null;
  exam_date: string | null;
  answer_count: number;
  review_count: number;
};

export type DemoLearner = {
  learner_id: string;
  is_synthetic: boolean;
  native_language: string | null;
  age: number | null;
  years_english: number | null;
  overall_band: number | null;
  bands: Partial<Record<DemoSkill, number | null>>;
  target_band: number | null;
  hours_per_week: number | null;
  rest_days: number | null;
  /** Ngày nghỉ trong tuần, 0 = Chủ nhật … 6 = Thứ bảy. */
  rest_weekdays: number[];
  exam_date: string | null;
  joined_at: string | null;
  placement_at: string | null;
  weaknesses: string[];
  profile_dimensions: Record<string, number | null>;
  answers: DemoAnswerSummary[];
  error_summary: DemoErrorSummary[];
};

export type Page<T> = { total: number; items: T[] };

export type DemoAnswerFilter = {
  skill?: "writing" | "speaking";
  learner_id?: string;
  review?: boolean;
  limit?: number;
  offset?: number;
};

export function listDemoLearners({ limit = 50, offset = 0 }: { limit?: number; offset?: number }, fetchImpl: typeof fetch = fetch) {
  return request<Page<DemoLearnerSummary>>(`/demo/learners?limit=${limit}&offset=${offset}`, { method: "GET" }, fetchImpl);
}

export function getDemoLearner(id: string, fetchImpl: typeof fetch = fetch) {
  return request<DemoLearner>(`/demo/learners/${encodeURIComponent(id)}`, { method: "GET" }, fetchImpl);
}

export function listDemoAnswers(filter: DemoAnswerFilter, fetchImpl: typeof fetch = fetch) {
  const search = new URLSearchParams();
  if (filter.skill) search.set("skill", filter.skill);
  if (filter.learner_id) search.set("learner_id", filter.learner_id);
  if (filter.review !== undefined) search.set("review", String(filter.review));
  search.set("limit", String(filter.limit ?? 50));
  search.set("offset", String(filter.offset ?? 0));
  return request<Page<DemoAnswerSummary>>(`/demo/answers?${search}`, { method: "GET" }, fetchImpl);
}

export function getDemoAnswer(id: number, fetchImpl: typeof fetch = fetch) {
  return request<DemoAnswer>(`/demo/answers/${id}`, { method: "GET" }, fetchImpl);
}

export type DemoProfileUpdate = {
  target_band: number;
  exam_date: string | null;
  hours_per_week: number;
  rest_weekdays: number[];
};

/** Lưu mục tiêu và lịch học từ màn Cài đặt; trả hồ sơ mới. */
export function updateDemoProfile(id: string, body: DemoProfileUpdate, fetchImpl: typeof fetch = fetch) {
  return request<DemoLearner>(
    `/demo/learners/${encodeURIComponent(id)}/profile`,
    { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(body) },
    fetchImpl,
  );
}
