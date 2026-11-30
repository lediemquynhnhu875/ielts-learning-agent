import { WithSession } from "@/components/with-session";
import { LearnerOnly } from "@/components/learner-only";
import { ExamCatalog } from "@/features/mock-exams/components/exam-catalog";

export default function Page() {
  return <WithSession>{(user) => (user?.role !== "learner" ? <LearnerOnly /> : <ExamCatalog />)}</WithSession>;
}
