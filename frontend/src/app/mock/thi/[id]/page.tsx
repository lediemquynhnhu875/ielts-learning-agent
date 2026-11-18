import { Suspense } from "react";
import { LearnerOnly } from "@/components/learner-only";
import { DetailSkeleton } from "@/features/exercise-detail/detail-states";
import { ExamSessionScreen } from "@/features/mock-exams/exam-session";
import { mockSession } from "@/mock-data/session";

export default function Page({ params }: PageProps<"/mock/thi/[id]">) {
  if (mockSession?.role !== "learner") return <LearnerOnly />;
  return (
    <Suspense fallback={<DetailSkeleton />}>
      <SessionRoute params={params} />
    </Suspense>
  );
}

async function SessionRoute({ params }: Pick<PageProps<"/mock/thi/[id]">, "params">) {
  const { id } = await params;
  return <ExamSessionScreen id={id} />;
}
