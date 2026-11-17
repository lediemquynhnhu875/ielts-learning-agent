import { LearnerOnly } from "@/components/learner-only";
import { ExamCatalog } from "@/features/mock-exams/exam-catalog";
import { mockSession } from "@/mock-data/session";

export default function Page() {
  if (mockSession?.role !== "learner") return <LearnerOnly />;
  return <ExamCatalog />;
}
