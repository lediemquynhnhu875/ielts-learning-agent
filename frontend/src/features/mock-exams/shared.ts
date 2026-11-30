import { BookIcon, HeadphonesIcon, MicIcon, PenIcon } from "@/components/icons";
import type { ExamSession, ExamSkill } from "@/features/mock-exams/api";

export const skills = {
  listening: { label: "Nghe", name: "Listening", description: "4 Part · 40 câu · khoảng 30 phút", Icon: HeadphonesIcon },
  reading: { label: "Đọc", name: "Reading", description: "3 Passage · 40 câu · 60 phút", Icon: BookIcon },
  writing: { label: "Viết", name: "Writing", description: "2 Task · 60 phút", Icon: PenIcon },
  speaking: { label: "Nói", name: "Speaking", description: "3 Part · 11–14 phút", Icon: MicIcon },
} as const;

export const allSkills = ["listening", "reading", "writing", "speaking"] as const;

export const button = "inline-flex min-h-11 items-center justify-center gap-2 rounded-full px-5 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy disabled:cursor-not-allowed disabled:opacity-55";
export const primaryButton = `${button} bg-navy text-cream enabled:hover:bg-navy-deep`;
export const secondaryButton = `${button} border border-navy/20 bg-white/70 text-navy enabled:hover:bg-white`;
export const panel = "glass rounded-[28px] p-5 sm:p-7";

export const errorMessage = (error: unknown) => error instanceof Error ? error.message : "Không kết nối được backend.";

export function sectionLabel(session: ExamSession, skill: ExamSkill) {
  const section = session.sections[skill];
  if (section.grading === "pending") return "Chờ chấm";
  if (section.status === "submitted") return "Đã nộp";
  if (section.status === "active" || section.status === "paused") return "Đang làm";
  return section.status === "unavailable" ? "Chưa có đề" : "Chưa bắt đầu";
}

export function firstOpenSkill(session: ExamSession): ExamSkill | undefined {
  const next = allSkills.find((skill) => session.sections[skill].status !== "submitted");
  return next && ["ready", "active", "paused"].includes(session.sections[next].status) ? next : undefined;
}

export function safeAddress(value: string | null | undefined, allowRelative = false) {
  if (!value) return null;
  if (allowRelative && /^\/(?![\\/])/.test(value)) return value;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

export function safeImageAddress(value: string | null | undefined) {
  if (value && /^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}$/.test(value)) return value;
  return safeAddress(value, true);
}
