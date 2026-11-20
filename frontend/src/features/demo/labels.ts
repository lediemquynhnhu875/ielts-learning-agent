import type { DemoAnswer, DemoAnswerSummary } from "@/lib/api/demo";
import type { ReviewCase } from "@/mock-data/reviews";

/** Tên tiếng Việt của mã lỗi trong dữ liệu sinh; bỏ tiền tố kỹ năng (`WRI.`, `SPE.`). */
const ERROR_LABELS: Record<string, string> = {
  "GRA.ARTICLE": "Mạo từ",
  "GRA.PLURAL": "Số ít / số nhiều",
  "GRA.TENSE": "Thì động từ",
  "GRA.SV_AGREEMENT": "Hòa hợp chủ ngữ – động từ",
  "GRA.PREPOSITION": "Giới từ",
  "GRA.WORD_ORDER": "Trật tự từ",
  "GRA.FRAGMENT_RUN_ON": "Câu cụt, câu dính",
  "GRA.PUNCTUATION": "Dấu câu",
  "GRA.INCOMPLETE_SENTENCE": "Câu thiếu thành phần",
  "GRA.SIMPLE_ONLY": "Chỉ dùng câu đơn",
  "LEX.COLLOCATION": "Kết hợp từ (collocation)",
  "LEX.WRONG_WORD": "Dùng sai từ",
  "LEX.WORD_FORM": "Sai dạng từ",
  "LEX.SPELLING": "Chính tả",
  "LEX.INFORMAL_REGISTER": "Văn phong thân mật",
  "LEX.LIMITED_RANGE": "Vốn từ hạn chế",
  "LEX.MEMORIZED_PHRASES": "Cụm từ học thuộc",
  "LEX.IDIOM_MISUSE": "Dùng sai thành ngữ",
  "LEX.NO_PARAPHRASE": "Không diễn đạt lại đề",
  "CC.MECHANICAL_LINKER": "Từ nối máy móc",
  "CC.POOR_PARAGRAPHING": "Chia đoạn chưa hợp lý",
  "TA.NO_OVERVIEW": "Thiếu câu tổng quan",
  "TA.UNSELECTIVE_DATA": "Không chọn lọc số liệu",
  "TA.WRONG_DATA": "Sai số liệu",
  "TR.UNCLEAR_POSITION": "Quan điểm chưa rõ",
  "TR.UNDEVELOPED_IDEA": "Ý chưa được phát triển",
  "FC.FILLER": "Từ đệm",
  "FC.REPETITION": "Lặp từ",
  "FC.SHORT_ANSWER": "Trả lời quá ngắn",
  "FC.SHORT_LONG_TURN": "Part 2 nói quá ngắn",
  "FC.WEAK_LINKING": "Liên kết ý yếu",
};

export function errorLabel(code: string): string {
  const key = code.replace(/^(WRI|SPE)\./, "");
  return ERROR_LABELS[key] ?? key;
}

const SUBTYPE_LABELS: Record<string, string> = {
  line: "Biểu đồ đường",
  bar: "Biểu đồ cột",
  pie: "Biểu đồ tròn",
  table: "Bảng số liệu",
  process: "Quy trình",
  map: "Bản đồ",
  mixed: "Biểu đồ kết hợp",
  opinion: "Opinion",
  discuss_both: "Discussion",
  advantages_disadvantages: "Advantages–disadvantages",
  problem_solution: "Problem–solution",
  two_part: "Two-part question",
};

/** Tiêu đề một bài làm sinh: "Writing Task 2 · Discussion · W2-13", "Speaking Part 1–3 · bài #70". */
export function answerTitle(answer: Pick<DemoAnswerSummary, "answer_id" | "skill" | "task_type" | "task_subtype" | "task_id">): string {
  if (answer.skill === "speaking") return `Speaking Part 1–3 · bài #${answer.answer_id}`;
  const task = answer.task_type === "task1" ? "Task 1" : "Task 2";
  const subtype = answer.task_subtype ? SUBTYPE_LABELS[answer.task_subtype] ?? answer.task_subtype : null;
  return ["Writing " + task, subtype, answer.task_id].filter(Boolean).join(" · ");
}

export const answerHref = (answerId: number) => `/history/${answerId}`;

/** Bài luyện tương ứng với điểm yếu: đề Writing/Speaking đang phát hành. */
export const practiceHref = (skill: "writing" | "speaking") => (skill === "writing" ? "/writing/wr-001" : "/exercises/sp-002");

export const learnerLabel = (learnerId: string | null) => (learnerId ? `Học viên ${learnerId}` : "Học viên ẩn danh");

/** Lý do vào hàng đợi duyệt, như backend đánh dấu `drift_exceeded_review`. */
export function reviewReason(answer: Pick<DemoAnswerSummary, "band_drift" | "target_band" | "estimated_band">): string {
  const drift = answer.band_drift === null ? null : Math.abs(answer.band_drift).toFixed(1);
  return drift ? `Model độc lập lệch ${drift} band so với kịch bản` : "Cần giáo viên kiểm tra";
}

/** Nhãn hai nguồn điểm của ca duyệt dữ liệu sinh (thay cho "Giám khảo A/B"). */
export const DEMO_REVIEW_LABELS = {
  a: "Band kịch bản",
  b: "Model độc lập",
  note: "A là band người học giả lập được sinh để đạt; B là band một model khác ước lượng lại. Bấm dẫn chứng để tô trong bài.",
} as const;

/**
 * Bài Writing sinh → ca duyệt điểm. A = band kịch bản theo tiêu chí, kèm câu lỗi đã cài làm dẫn chứng;
 * B = band model độc lập kèm nhận xét. Không tự tính điểm cuối (ui-rules mục 2).
 */
export function toReviewCase(answer: DemoAnswer): ReviewCase {
  return {
    id: String(answer.answer_id),
    skill: answer.skill,
    title: answerTitle(answer),
    learner: learnerLabel(answer.learner_id),
    submittedAt: null,
    reason: reviewReason(answer),
    response: answer.text,
    labels: DEMO_REVIEW_LABELS,
    highlights: answer.errors.filter((e) => e.verified && e.snippet).map((e) => e.snippet),
    criteria: answer.criteria.map((c) => ({
      code: c.code,
      name: c.name,
      a: c.profile_band,
      b: c.model_band,
      evidenceA: c.evidence[0] ?? "",
      evidenceB: "",
      commentA: c.evidence.length ? `Lỗi đã cài: ${c.evidence.map((e) => `“${e}”`).join(", ")}` : "Không cài lỗi riêng cho tiêu chí này.",
      commentB: c.model_rationale || "Model không ghi nhận xét.",
    })),
  };
}

const DIMENSION_LABELS: Record<string, string> = {
  task_response: "Task Response",
  coherence: "Coherence and Cohesion",
  lexical_resource: "Lexical Resource",
  grammar: "Grammatical Range and Accuracy",
};

/** Tiêu chí Writing thấp nhất trong hồ sơ (UC01 bước 7); hòa thì lấy theo thứ tự backend trả. */
export function weakestDimension(dimensions: Record<string, number | null>): string | null {
  const scored = Object.entries(dimensions).filter((entry): entry is [string, number] => entry[1] !== null);
  if (!scored.length) return null;
  const [key] = scored.reduce((low, cur) => (cur[1] < low[1] ? cur : low));
  return DIMENSION_LABELS[key] ?? key;
}

/** Nhóm lý do validator loại một lượt sinh (mã do backend phân loại). */
export const REJECTION_LABELS: Record<string, string> = {
  too_long: "Bài dài quá giới hạn từ",
  too_short: "Bài ngắn hơn mức tối thiểu",
  missing_planned_errors: "Thiếu lỗi theo kế hoạch cài",
  sentence_length: "Độ dài câu ngoài khoảng cho phép",
  long_words: "Tỉ lệ từ dài quá cao",
  vietnamese_text: "Có ký tự tiếng Việt",
  off_task: "Nói về đề bài hoặc nhắc tới band/AI",
  other: "Lý do khác",
};
