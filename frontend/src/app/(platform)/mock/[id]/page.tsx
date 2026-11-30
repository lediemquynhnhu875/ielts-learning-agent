import { WithSession } from "@/components/with-session";
import { notFound, redirect } from "next/navigation";
import { Suspense } from "react";
import { LearnerOnly } from "@/components/learner-only";
import { SpeakingStart } from "@/features/learner/speaking-start";
import { DetailError, DetailSkeleton } from "@/features/exercise-bank/components/detail/detail-states";
import { loadPlayable } from "@/features/practice/load-playable";
import { TestSession } from "@/features/practice/components/test-session";
import { isUuid } from "@/lib/backend/proxy-rules";
import { speakingExercises } from "@/mock-data/speaking";
import { writingExercises } from "@/mock-data/writing";

/**
 * Màn làm bài chế độ Thi, chỉ cho người học. Id là runtime data (không có generateStaticParams) nên đọc trong Suspense.
 * Reading/Listening (UUID): màn làm bài chế độ Thi. Speaking: phiên chỉ ghi âm (ui-rules #5).
 * Writing: màn viết có hẹn giờ (ui-rules #11), cùng một màn cho luyện và thi.
 */
export default function Page(props: PageProps<"/mock/[id]">) {
  return <WithSession>{(user) => (user?.role !== "learner" ? <LearnerOnly /> : <PageBody {...props} />)}</WithSession>;
}

function PageBody({ params }: PageProps<"/mock/[id]">) {
  return (
    <Suspense fallback={<DetailSkeleton />}>
      <MockTest params={params} />
    </Suspense>
  );
}

async function MockTest({ params }: { params: PageProps<"/mock/[id]">["params"] }) {
  const { id } = await params;
  if (!isUuid(id)) {
    const speaking = speakingExercises.find((item) => item.id === id && item.status === "verified");
    if (speaking) return <SpeakingStart exercise={speaking} exam />;
    if (writingExercises.some((item) => item.id === id && item.status === "verified")) redirect(`/writing/${id}`);
    notFound();
  }
  const playable = await loadPlayable(id);
  if ("error" in playable) return <DetailError message={playable.error} />;
  return <TestSession exercise={playable} mode="mock" />;
}
