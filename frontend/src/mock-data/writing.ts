/**
 * DỮ LIỆU GIẢ LẬP (mock) cho đề Writing, chưa lấy từ backend.
 * Thời gian, số từ tối thiểu và tiêu chí chấm theo UC-02 trong đề tài.
 * Đề Task 2 lấy từ ví dụ trong đề tài; đề Task 1 viết tạm cho giao diện.
 */
import type { ContentItemBase } from "./types";

export type WritingTask = "task1" | "task2";

export type WritingTaskInfo = {
  label: string;
  minutes: number;
  minWords: number;
  /** Tiêu chí đầu khác nhau giữa hai task; ba tiêu chí còn lại dùng chung. */
  criteria: [string, string, string, string];
};

const sharedCriteria = ["Coherence and Cohesion", "Lexical Resource", "Grammatical Range and Accuracy"] as const;

export const writingTaskInfo: Record<WritingTask, WritingTaskInfo> = {
  task1: { label: "Task 1", minutes: 20, minWords: 150, criteria: ["Task Achievement", ...sharedCriteria] },
  task2: { label: "Task 2", minutes: 40, minWords: 250, criteria: ["Task Response", ...sharedCriteria] },
};

export type WritingExercise = ContentItemBase & {
  skill: "writing";
  task: WritingTask;
  /** Dạng đề, ví dụ Discussion. Chưa có cột riêng trong schema. */
  essayType: string | null;
  /** Đề bài đầy đủ. Writing chưa có cột tiêu đề nên card dùng nguyên đề (chưa chốt). */
  prompt: string;
  license: string;
  author: string;
};

export const writingExercises: WritingExercise[] = [
  {
    id: "wr-001",
    skill: "writing",
    task: "task2",
    essayType: "Discussion",
    prompt:
      "Many cities like Ho Chi Minh City are considering restricting motorbikes in the city centre. Discuss both views and give your opinion.",
    topic: "Transport",
    targetBand: 6.5,
    source: "self_written",
    license: "unconfirmed",
    author: "unconfirmed",
    status: "verified",
    model: null,
    promptVersion: null,
    createdAt: "2026-10-20T09:12:00+07:00",
    reportCount: 0,
  },
  {
    id: "wr-002",
    skill: "writing",
    task: "task1",
    essayType: "Bar chart",
    prompt:
      "The chart below shows the number of visitors to three museums in a city over four years. Summarise the information by selecting and reporting the main features, and make comparisons where relevant.",
    topic: "Tourism",
    targetBand: 6.0,
    source: "llm_generated_verified",
    license: "unconfirmed",
    author: "unconfirmed",
    status: "spare",
    model: "gemini-flash",
    promptVersion: "writing-prompt-v1",
    createdAt: "2026-10-21T10:30:00+07:00",
    reportCount: 0,
  },
];
