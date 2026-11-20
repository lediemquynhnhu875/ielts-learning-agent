import { describe, expect, it } from "vitest";
import type { DemoAnswer } from "@/lib/api/demo";
import { answerTitle, errorLabel, reviewReason, toReviewCase } from "./labels";

const answer: DemoAnswer = {
  answer_id: 54,
  skill: "writing",
  task_type: "task2",
  task_subtype: "discuss_both",
  task_id: "W2-13",
  learner_id: "L-0036",
  target_band: 8,
  estimated_band: 6,
  band_drift: -2,
  validation_status: "drift_exceeded_review",
  review_required: true,
  word_count: 342,
  error_count: 2,
  split: "test",
  text: "People has a level of life.",
  parts: [],
  errors: [
    { code: "WRI.LEX.COLLOCATION", snippet: "level of life", part_id: null, verified: true, criterion: "LR" },
    { code: "WRI.TR.UNCLEAR_POSITION", snippet: "", part_id: null, verified: true, criterion: "TR" },
    { code: "WRI.GRA.SV_AGREEMENT", snippet: "People has", part_id: null, verified: false, criterion: "GRA" },
  ],
  criteria: [
    { code: "TR", name: "Task Response", profile_band: 8, model_band: 6, model_rationale: "Clear.", disputed: true, evidence: [] },
    { code: "LR", name: "Lexical Resource", profile_band: 8, model_band: 7.5, model_rationale: "", disputed: false, evidence: ["level of life"] },
  ],
  max_band_drift: 1,
  evaluator_model: "judge",
  generator_model: "gen",
};

describe("nhãn dữ liệu sinh", () => {
  it("đặt tên lỗi tiếng Việt, bỏ tiền tố kỹ năng, giữ mã lạ nguyên văn", () => {
    expect(errorLabel("WRI.LEX.COLLOCATION")).toBe("Kết hợp từ (collocation)");
    expect(errorLabel("GRA.TENSE")).toBe("Thì động từ");
    expect(errorLabel("SPE.XYZ.NEW")).toBe("XYZ.NEW");
  });

  it("đặt tiêu đề bài Writing và Speaking", () => {
    expect(answerTitle(answer)).toBe("Writing Task 2 · Discussion · W2-13");
    expect(answerTitle({ ...answer, task_type: "task1", task_subtype: "line", task_id: "W1-03" })).toBe("Writing Task 1 · Biểu đồ đường · W1-03");
    expect(answerTitle({ ...answer, skill: "speaking", answer_id: 70 })).toBe("Speaking Part 1–3 · bài #70");
  });

  it("nêu độ lệch tuyệt đối trong lý do duyệt", () => {
    expect(reviewReason(answer)).toBe("Model độc lập lệch 2.0 band so với kịch bản");
    expect(reviewReason({ ...answer, band_drift: null })).toBe("Cần giáo viên kiểm tra");
  });
});

describe("toReviewCase", () => {
  const item = toReviewCase(answer);

  it("A là band kịch bản kèm câu lỗi đã cài, B là band model độc lập kèm nhận xét", () => {
    expect(item.labels?.a).toBe("Band kịch bản");
    expect(item.criteria[0]).toMatchObject({ code: "TR", a: 8, b: 6, evidenceA: "", evidenceB: "", commentB: "Clear." });
    expect(item.criteria[1]).toMatchObject({ evidenceA: "level of life", commentA: "Lỗi đã cài: “level of life”", commentB: "Model không ghi nhận xét." });
  });

  it("chỉ tô lỗi đã kiểm chứng và có câu trích; không có thời điểm nộp", () => {
    expect(item.highlights).toEqual(["level of life"]);
    expect(item.submittedAt).toBeNull();
    expect(item.id).toBe("54");
    expect(item.learner).toBe("Học viên L-0036");
  });
});
