import { connection } from "next/server";
import {
  getDemoAnswer,
  getDemoLearner,
  getDemoStats,
  listDemoAnswers,
  listDemoLearners,
  type DemoAnswer,
  type DemoAnswerSummary,
  type DemoLearner,
  type DemoLearnerSummary,
  type DemoStats,
} from "@/lib/api/demo";
import { ApiError } from "@/lib/api/errors";
import { createServerFetch } from "@/lib/backend/server-fetch";

export type Loaded<T> = { data: T } | { error: string; status: number };

async function load<T>(fn: (f: typeof fetch) => Promise<T>): Promise<Loaded<T>> {
  // Đọc lúc có request: dữ liệu ở PostgreSQL, không đóng băng lúc build.
  await connection();
  try {
    return { data: await fn(createServerFetch()) };
  } catch (error) {
    return error instanceof ApiError
      ? { error: error.message, status: error.status }
      : { error: "Lỗi không xác định khi đọc dữ liệu.", status: 500 };
  }
}

async function demoLearnerId(f: typeof fetch): Promise<string> {
  const id = process.env.DEMO_LEARNER_ID || (await listDemoLearners({ limit: 1 }, f)).items[0]?.learner_id;
  if (!id) throw new ApiError("Chưa có người học trong dữ liệu sinh. Chạy python scripts/import_synthetic.py.", 404);
  return id;
}

/**
 * Hồ sơ người học đang demo. `DEMO_LEARNER_ID` (phía server) chọn người học cụ thể;
 * mặc định là người có nhiều bài làm nhất trong `synthetic_demo`.
 */
export function loadDemoLearner(): Promise<Loaded<DemoLearner>> {
  return load(async (f) => getDemoLearner(await demoLearnerId(f), f));
}

/**
 * Hồ sơ kèm chi tiết bài Writing gần nhất (để hiện điểm theo tiêu chí).
 * Không truyền `id`: người học đang demo; giáo viên truyền id học viên.
 */
export function loadDemoLearnerStats(id?: string): Promise<Loaded<{ learner: DemoLearner; latestWriting: DemoAnswer | null }>> {
  return load(async (f) => {
    const learner = await getDemoLearner(id ?? (await demoLearnerId(f)), f);
    const last = learner.answers.filter((a) => a.skill === "writing").at(-1);
    return { learner, latestWriting: last ? await getDemoAnswer(last.answer_id, f) : null };
  });
}

/** Hàng đợi duyệt: bài Writing có band model độc lập lệch quá ngưỡng so với kịch bản. */
export function loadReviewQueue(): Promise<Loaded<{ total: number; items: DemoAnswerSummary[] }>> {
  return load((f) => listDemoAnswers({ skill: "writing", review: true, limit: 200 }, f));
}

export function loadDemoAnswer(id: number): Promise<Loaded<DemoAnswer>> {
  return load((f) => getDemoAnswer(id, f));
}

/** Toàn bộ học viên (200), giáo viên lọc ở trình duyệt. */
export function loadAllLearners(): Promise<Loaded<{ total: number; items: DemoLearnerSummary[] }>> {
  return load((f) => listDemoLearners({ limit: 200 }, f));
}

/** Toàn bộ bài làm sinh (87), giáo viên lọc ở trình duyệt. */
export function loadAllAnswers(): Promise<Loaded<{ total: number; items: DemoAnswerSummary[] }>> {
  return load((f) => listDemoAnswers({ limit: 200 }, f));
}

export function loadDemoStats(): Promise<Loaded<DemoStats>> {
  return load((f) => getDemoStats(f));
}
