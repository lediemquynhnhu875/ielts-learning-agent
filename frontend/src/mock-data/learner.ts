/**
 * DỮ LIỆU GIẢ LẬP (mock): hồ sơ người học, điểm ước lượng, điểm yếu, kế hoạch học và thẻ ôn tập.
 * Bám theo UC01 (kiểm tra đầu vào), UC06 (điểm yếu 3 tầng, kế hoạch theo tuần, SM-2) và UC07 (tiến độ)
 * trong use-case.docx, và ERD 3 (Personalization) trong DATABASE_CONTEXT.md.
 * Backend chưa có endpoint hồ sơ/kế hoạch; khi có API thì thay file này bằng API client.
 * Band là số do backend trả (giả lập), client không tự tính (ui-rules mục 2).
 */
import type { Skill } from "./types";

export type LearnerProfile = {
  targetBand: number;
  /** `null`: chưa khai ngày thi, kế hoạch cuốn chiếu theo tuần (UC06 3b). */
  examDate: string | null;
  dailyMinutes: number;
  /** 0 = Chủ nhật … 6 = Thứ bảy. */
  restDays: number[];
  /** Đồng ý lưu audio Speaking mặc định (yêu cầu riêng tư). */
  saveAudio: boolean;
};

export const mockProfile: LearnerProfile = {
  targetBand: 7.0,
  examDate: "2027-03-20",
  dailyMinutes: 60,
  restDays: [0],
  saveAudio: false,
};

/** Một điểm trên biểu đồ tiến độ: mọi band truy được về bài làm cụ thể (UC07). */
export type BandPoint = {
  date: string;
  band: number;
  /** Bài làm tạo ra điểm này. */
  attempt: string;
  href: string;
  /** Đầu vào, luyện tập hay thi thử. */
  kind: "placement" | "practice" | "mock";
  /** Speaking gõ chữ, hoặc chờ giáo viên: hiện "Tạm tính". */
  provisional?: boolean;
};

export const bandHistory: Record<Skill, BandPoint[]> = {
  reading: [
    { date: "2026-10-12", band: 6.0, attempt: "Đầu vào · The Mangrove Forest of Can Gio", href: "/exercises/rl-001", kind: "placement" },
    { date: "2026-10-19", band: 6.0, attempt: "Luyện · Ho Chi Minh City's First Metro Line", href: "/exercises/rl-002", kind: "practice" },
    { date: "2026-10-30", band: 6.5, attempt: "Thi thử · Reading 01", href: "/mock", kind: "mock" },
    { date: "2026-11-09", band: 6.5, attempt: "Luyện · Cai Rang Floating Market", href: "/exercises/rl-003", kind: "practice" },
  ],
  listening: [
    { date: "2026-10-12", band: 6.5, attempt: "Đầu vào · Listening Part 1", href: "/mock", kind: "placement" },
  ],
  writing: [
    { date: "2026-10-12", band: 5.5, attempt: "Đầu vào · Writing Task 2: Transport", href: "/writing/wr-001", kind: "placement" },
    { date: "2026-10-26", band: 5.5, attempt: "Luyện · Writing Task 1: Tourism", href: "/writing/wr-002", kind: "practice" },
    { date: "2026-11-08", band: 6.0, attempt: "Luyện · Writing Task 2: Education", href: "/writing/wr-003", kind: "practice" },
  ],
  speaking: [
    { date: "2026-10-12", band: 5.5, attempt: "Đầu vào · Speaking Part 1–2 (gõ chữ)", href: "/exercises/sp-002", kind: "placement", provisional: true },
    { date: "2026-10-29", band: 6.0, attempt: "Thi thử · Speaking: Someone who helped you", href: "/exercises/sp-003", kind: "mock" },
    { date: "2026-11-11", band: 6.0, attempt: "Thi thử · Speaking: A project with others", href: "/exercises/sp-005", kind: "mock", provisional: true },
  ],
};

/** Band ước lượng hiện tại từng kỹ năng và tổng, như backend trả. `null`: chưa đủ dữ liệu. */
export const currentBands: { overall: number | null; skills: Record<Skill, number | null> } = {
  overall: 6.0,
  skills: { reading: 6.5, listening: 6.5, writing: 6.0, speaking: 6.0 },
};

export type Placement = {
  status: "not_started" | "in_progress" | "done";
  takenAt: string | null;
  bands: Record<Skill, number | null>;
  /** Tiêu chí yếu nhất sau bài đầu vào (UC01 bước 7). */
  weakestCriterion: string | null;
};

export const mockPlacement: Placement = {
  status: "done",
  takenAt: "2026-10-12T19:30:00+07:00",
  bands: { reading: 6.0, listening: 6.5, writing: 5.5, speaking: 5.5 },
  weakestCriterion: "Writing · Task Response",
};

/** Cấu trúc bài kiểm tra đầu vào rút gọn (UC01 bước 1). */
export const placementSections: { skill: Skill; title: string; minutes: number; detail: string; href: string }[] = [
  { skill: "listening", title: "Listening", minutes: 10, detail: "Hai đoạn audio sinh từ kịch bản đã kiểm chứng, nghe một lần.", href: "/mock" },
  { skill: "reading", title: "Reading", minutes: 20, detail: "Một bài đọc học thuật, nhiều dạng câu hỏi.", href: "/mock" },
  { skill: "writing", title: "Writing", minutes: 40, detail: "Một đề Task 2, tối thiểu 250 từ.", href: "/writing/wr-001" },
  { skill: "speaking", title: "Speaking", minutes: 8, detail: "Part 1 và Part 2 rút gọn. Không có micro thì gõ chữ, band ghi \"tạm tính\".", href: "/exercises/sp-002" },
];

/** Điểm tiêu chí lần chấm gần nhất (Writing, Speaking), kèm điểm từng giám khảo (ui-rules mục 2). */
export type CriterionScore = {
  code: string;
  name: string;
  band: number | null;
  a: number | null;
  b: number | null;
  /** "reconciled": đã qua đối chiếu; "pending": chờ giáo viên. */
  state?: "reconciled" | "pending";
  note?: string;
};

export const criterionScores: Record<"writing" | "speaking", CriterionScore[]> = {
  writing: [
    { code: "TR", name: "Task Response", band: 5.5, a: 5.5, b: 5.5 },
    { code: "CC", name: "Coherence and Cohesion", band: 6.0, a: 6.0, b: 6.0 },
    { code: "LR", name: "Lexical Resource", band: 6.5, a: 7.0, b: 6.0, state: "reconciled" },
    { code: "GRA", name: "Grammatical Range and Accuracy", band: 6.0, a: 6.0, b: 6.0 },
  ],
  speaking: [
    { code: "FC", name: "Fluency and Coherence", band: 6.0, a: 6.0, b: 6.0 },
    { code: "LR", name: "Lexical Resource", band: 6.0, a: 6.0, b: 6.5 },
    { code: "GRA", name: "Grammatical Range and Accuracy", band: null, a: 5.5, b: 6.5, state: "pending" },
    { code: "PR", name: "Pronunciation", band: null, a: null, b: null, note: "Chưa hiệu chỉnh thành band IELTS" },
  ],
};

/** Tỉ lệ đúng theo dạng câu hỏi (Reading, Listening). */
export const questionTypeAccuracy: Record<"reading" | "listening", { type: string; correct: number; total: number }[]> = {
  reading: [
    { type: "True/False/Not Given", correct: 11, total: 20 },
    { type: "Matching Headings", correct: 9, total: 12 },
    { type: "Sentence Completion", correct: 13, total: 16 },
    { type: "Multiple Choice", correct: 7, total: 8 },
  ],
  listening: [
    { type: "Form Completion", correct: 8, total: 10 },
    { type: "Multiple Choice", correct: 3, total: 5 },
  ],
};

/** Điểm yếu ghi theo 3 tầng: kỹ năng → tiêu chí hoặc dạng câu → lỗi cụ thể (UC06 bước 1). */
export type Weakness = {
  id: string;
  skill: Skill;
  area: string;
  detail: string;
  /** Số lần gặp trong 14 ngày gần nhất. */
  count: number;
  /** Bài làm minh họa (UC07 bước 3). */
  example: { label: string; href: string };
  /** Bài luyện tương ứng (UC07 bước 4). */
  practice: { label: string; href: string };
};

export const weaknesses: Weakness[] = [
  {
    id: "wk-tfng",
    skill: "reading",
    area: "True/False/Not Given",
    detail: "Nhầm Not Given với False khi bài có từ gần nghĩa nhưng không nói tới ý của câu hỏi.",
    count: 6,
    example: { label: "Câu 3 · The Mangrove Forest of Can Gio", href: "/exercises/rl-001" },
    practice: { label: "Luyện Reading T/F/NG", href: "/exercises" },
  },
  {
    id: "wk-tr",
    skill: "writing",
    area: "Task Response",
    detail: "Nêu quan điểm ở mở bài nhưng thân bài chỉ bàn một phía, chưa trả lời đủ đề Discussion.",
    count: 3,
    example: { label: "Writing Task 2: Transport", href: "/writing/wr-001" },
    practice: { label: "Viết lại Task 2: Education", href: "/writing/wr-003" },
  },
  {
    id: "wk-gra-speaking",
    skill: "speaking",
    area: "Grammatical Range and Accuracy",
    detail: "Dùng thì hiện tại đơn khi kể chuyện quá khứ ở Part 2; ít câu phức.",
    count: 4,
    example: { label: "Speaking: Someone who helped you", href: "/exercises/sp-003" },
    practice: { label: "Thi thử Speaking: A place to return to", href: "/exercises/sp-002" },
  },
  {
    id: "wk-mcq-listening",
    skill: "listening",
    area: "Multiple Choice",
    detail: "Chọn phương án được nhắc tới đầu tiên, bỏ lỡ chỗ người nói đổi ý.",
    count: 2,
    example: { label: "Listening Part 1", href: "/mock" },
    practice: { label: "Luyện Listening", href: "/exercises" },
  },
];

/** Một mục trong kế hoạch: luôn truy ngược được về một điểm yếu (UC06, tiêu chí chấp nhận). */
export type PlanItem = {
  id: string;
  skill: Skill;
  title: string;
  minutes: number;
  weaknessId: string | null;
  href: string;
  done: boolean;
};

export type PlanDay = { date: string; rest?: boolean; items: PlanItem[] };

/** Hôm nay theo dữ liệu giả lập; trang dùng ngày này để đánh dấu "Hôm nay". */
export const planToday = "2026-11-13";

export const weekPlan: PlanDay[] = [
  {
    date: "2026-11-09",
    items: [
      { id: "p1", skill: "reading", title: "Reading T/F/NG: 1 bài đọc", minutes: 25, weaknessId: "wk-tfng", href: "/exercises", done: true },
      { id: "p2", skill: "writing", title: "Đọc lại nhận xét Task Response", minutes: 15, weaknessId: "wk-tr", href: "/writing/wr-001", done: true },
    ],
  },
  {
    date: "2026-11-10",
    items: [
      { id: "p3", skill: "listening", title: "Listening Multiple Choice: 1 part", minutes: 20, weaknessId: "wk-mcq-listening", href: "/exercises", done: false },
    ],
  },
  {
    date: "2026-11-11",
    items: [
      { id: "p4", skill: "speaking", title: "Thi thử Speaking: A project with others", minutes: 15, weaknessId: "wk-gra-speaking", href: "/exercises/sp-005", done: true },
      { id: "p5", skill: "reading", title: "Reading T/F/NG: 1 bài đọc", minutes: 20, weaknessId: "wk-tfng", href: "/exercises", done: true },
    ],
  },
  {
    date: "2026-11-12",
    items: [
      { id: "p6", skill: "writing", title: "Writing Task 2: Environment", minutes: 40, weaknessId: "wk-tr", href: "/writing/wr-004", done: true },
    ],
  },
  {
    date: "2026-11-13",
    items: [
      { id: "p7", skill: "writing", title: "Viết Task 2: Education", minutes: 40, weaknessId: "wk-tr", href: "/writing/wr-003", done: false },
      { id: "p8", skill: "reading", title: "Reading T/F/NG: 1 bài đọc", minutes: 20, weaknessId: "wk-tfng", href: "/exercises", done: false },
    ],
  },
  {
    date: "2026-11-14",
    items: [
      { id: "p9", skill: "speaking", title: "Thi thử Speaking: A place to return to", minutes: 15, weaknessId: "wk-gra-speaking", href: "/exercises/sp-002", done: false },
      { id: "p10", skill: "listening", title: "Listening Form Completion", minutes: 20, weaknessId: "wk-mcq-listening", href: "/exercises", done: false },
    ],
  },
  // Chủ nhật: ngày nghỉ theo `mockProfile.restDays`.
  { date: "2026-11-15", rest: true, items: [] },
];

/** Thẻ ôn lặp lại theo SM-2 (UC06 bước 2), lấy từ lỗi đã ghi nhận. */
export type ReviewCard = { id: string; front: string; back: string; source: string };

export const reviewCards: ReviewCard[] = [
  { id: "c1", front: "have risen → ? (mốc 2024, kể quá khứ)", back: "had risen", source: "Writing Task 1: Tourism" },
  { id: "c2", front: "three time → ?", back: "three times", source: "Writing Task 1: Tourism" },
  { id: "c3", front: "Từ nối thay cho \"and then\" khi kể chuyện", back: "after that / later on / eventually", source: "Speaking: Someone who helped you" },
  { id: "c4", front: "Not Given hay False: bài không nhắc tới ý của câu hỏi", back: "Not Given", source: "The Mangrove Forest of Can Gio" },
  { id: "c5", front: "Từ đồng nghĩa trang trọng của \"a lot of\"", back: "a considerable number of / a great deal of", source: "Writing Task 2: Transport" },
];

export const srsDueToday = 12;
