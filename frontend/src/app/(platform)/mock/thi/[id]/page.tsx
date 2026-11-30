import { Suspense } from "react";
import { WithSession } from "@/components/with-session";
import { LearnerOnly } from "@/components/learner-only";
import { DetailSkeleton } from "@/features/exercise-bank/components/detail/detail-states";
import { ExamSessionScreen } from "@/features/mock-exams/components/exam-session";

export default function Page({ params }: PageProps<"/mock/thi/[id]">) {
  return (
    <WithSession>
      {(user) =>
        user?.role !== "learner" ? (
          <LearnerOnly />
        ) : (
          <Suspense fallback={<DetailSkeleton />}>
            <SessionRoute params={params} />
          </Suspense>
        )
      }
    </WithSession>
  );
}

async function SessionRoute({ params }: Pick<PageProps<"/mock/thi/[id]">, "params">) {
  const { id } = await params;
  return <ExamSessionScreen id={id} />;
}
