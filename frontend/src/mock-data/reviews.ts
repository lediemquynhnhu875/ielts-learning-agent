/**
 * DỮ LIỆU GIẢ LẬP (mock): hàng đợi duyệt điểm của giáo viên (UC03).
 * Ca vào hàng đợi khi hai giám khảo A và B lệch từ 1 band ở một tiêu chí, hoặc dẫn chứng chưa qua kiểm tra.
 * Agent Speaking đã có `POST /api/exam/sessions/{id}/teacher-review` (workflow LangGraph dừng ở teacher_review),
 * nhưng frontend chưa mở endpoint này vì backend chưa kiểm quyền (frontend/README.md); màn duyệt dùng mock.
 */
import type { Skill } from "./types";

export type ReviewCriterion = {
  code: string;
  name: string;
  a: number | null;
  b: number | null;
  /** Dẫn chứng trích nguyên văn từ bài làm hoặc transcript. */
  evidenceA: string;
  evidenceB: string;
  commentA: string;
  commentB: string;
};

export type ReviewCase = {
  id: string;
  skill: Extract<Skill, "writing" | "speaking">;
  title: string;
  learner: string;
  /** `null`: nguồn dữ liệu không có thời điểm nộp (dữ liệu sinh). */
  submittedAt: string | null;
  reason: string;
  /** Câu trả lời / bài viết để giáo viên đối chiếu. */
  response: string;
  criteria: ReviewCriterion[];
  /** Tên hai nguồn điểm; mặc định "Giám khảo A/B" (tên model ẩn). */
  labels?: { a: string; b: string; note: string };
  /** Đoạn tô thêm trong bài ngoài dẫn chứng của tiêu chí (ví dụ lỗi đã cài). */
  highlights?: string[];
};

export const reviewCases: ReviewCase[] = [
  {
    id: "rv-001",
    skill: "speaking",
    title: "Speaking: A project with others",
    learner: "Nguyễn Minh Anh",
    submittedAt: "2026-11-11T20:14:00+07:00",
    reason: "GRA lệch 1,0 band giữa hai giám khảo",
    response:
      "Last year I join a group project at university, we build a small website for our class to share notes. My role was to design the pages and I also help my friends when they have problem with the code. I learned that communication is more important than I think before.",
    criteria: [
      {
        code: "FC", name: "Fluency and Coherence", a: 6.0, b: 6.0,
        evidenceA: "My role was to design the pages", evidenceB: "My role was to design the pages",
        commentA: "Trả lời liền mạch, ít ngập ngừng.", commentB: "Ý nối tiếp hợp lý.",
      },
      {
        code: "LR", name: "Lexical Resource", a: 6.0, b: 6.5,
        evidenceA: "share notes", evidenceB: "communication is more important",
        commentA: "Từ vựng đủ dùng.", commentB: "Có vài cụm từ tự nhiên.",
      },
      {
        code: "GRA", name: "Grammatical Range and Accuracy", a: 5.5, b: 6.5,
        evidenceA: "Last year I join a group project", evidenceB: "My role was to design the pages and I also help my friends",
        commentA: "Sai thì quá khứ lặp lại nhiều lần.", commentB: "Có câu ghép, lỗi thì không cản hiểu.",
      },
    ],
  },
  {
    id: "rv-002",
    skill: "writing",
    title: "Writing Task 2: Transport",
    learner: "Lê Hoàng Nam",
    submittedAt: "2026-11-10T09:02:00+07:00",
    reason: "TR lệch 1,0 band giữa hai giám khảo",
    response:
      "Motorbikes are the main way of travelling in Ho Chi Minh City. Some people think the city centre should ban them because they cause traffic jams and pollution. However, many workers depend on motorbikes because public transport is still limited. In my opinion, the city should reduce motorbikes step by step while it builds more metro lines.",
    criteria: [
      {
        code: "TR", name: "Task Response", a: 5.5, b: 6.5,
        evidenceA: "In my opinion, the city should reduce motorbikes step by step", evidenceB: "However, many workers depend on motorbikes",
        commentA: "Bàn hai phía còn mỏng.", commentB: "Có đủ hai quan điểm và ý kiến riêng.",
      },
      {
        code: "CC", name: "Coherence and Cohesion", a: 6.0, b: 6.0,
        evidenceA: "However,", evidenceB: "However,",
        commentA: "Từ nối đơn giản.", commentB: "Mạch ý rõ.",
      },
      {
        code: "LR", name: "Lexical Resource", a: 6.0, b: 6.0,
        evidenceA: "public transport is still limited", evidenceB: "traffic jams and pollution",
        commentA: "Từ vựng đúng chủ đề.", commentB: "Đủ dùng.",
      },
      {
        code: "GRA", name: "Grammatical Range and Accuracy", a: 6.5, b: 6.0,
        evidenceA: "while it builds more metro lines", evidenceB: "because public transport is still limited",
        commentA: "Câu phức chính xác.", commentB: "Ít đa dạng cấu trúc.",
      },
    ],
  },
  {
    id: "rv-003",
    skill: "speaking",
    title: "Speaking: Someone who helped you",
    learner: "Phạm Thu Trang",
    submittedAt: "2026-11-09T21:40:00+07:00",
    reason: "Dẫn chứng của giám khảo B chưa qua kiểm tra; cần xem lại",
    response:
      "The person who helped me most is my older sister. When I prepared for the university entrance exam, I was very stressed, and she taught me how to make a timetable and take short breaks.",
    criteria: [
      {
        code: "FC", name: "Fluency and Coherence", a: 6.5, b: 6.5,
        evidenceA: "she taught me how to make a timetable", evidenceB: "she taught me how to make a timetable",
        commentA: "Kể chuyện mạch lạc.", commentB: "Mạch lạc.",
      },
      {
        code: "LR", name: "Lexical Resource", a: 6.5, b: 7.0,
        evidenceA: "university entrance exam", evidenceB: "take short breaks",
        commentA: "Từ đúng ngữ cảnh.", commentB: "Collocation tự nhiên.",
      },
      {
        code: "GRA", name: "Grammatical Range and Accuracy", a: 6.5, b: 6.5,
        evidenceA: "When I prepared for the university entrance exam, I was very stressed", evidenceB: "When I prepared for the university entrance exam",
        commentA: "Câu phức đúng.", commentB: "Đúng thì quá khứ.",
      },
    ],
  },
];

/** Số liệu chấm cho thống kê của giáo viên: tỉ lệ lệch theo tiêu chí (UC03 hậu điều kiện). */
export const disagreementStats: { skill: "writing" | "speaking"; criterion: string; rate: number; cases: number }[] = [
  { skill: "writing", criterion: "TR", rate: 0.18, cases: 34 },
  { skill: "writing", criterion: "CC", rate: 0.06, cases: 34 },
  { skill: "writing", criterion: "LR", rate: 0.12, cases: 34 },
  { skill: "writing", criterion: "GRA", rate: 0.09, cases: 34 },
  { skill: "speaking", criterion: "FC", rate: 0.07, cases: 27 },
  { skill: "speaking", criterion: "LR", rate: 0.11, cases: 27 },
  { skill: "speaking", criterion: "GRA", rate: 0.22, cases: 27 },
];

/** Tỉ lệ câu Reading/Listening qua kiểm chứng ngay lần đầu (UC05, tiêu chí chấp nhận). */
export const firstPassRate = { reading: 0.84, listening: 0.78, generated: 212 };
