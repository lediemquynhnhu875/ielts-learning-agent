import { WithSession } from "@/components/with-session";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { TeacherOnly } from "@/components/teacher-only";
import { toReviewCase } from "@/features/demo/labels";
import { loadDemoAnswer } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton } from "@/features/demo/states";
import { ReviewSession } from "@/features/reviews/review-session";

/** Màn duyệt điểm (UC03) cho một bài Writing sinh. `params` đọc trong Suspense như các trang [id] khác. */
export default function Page(props: PageProps<"/reviews/[id]">) {
  return <WithSession>{(user) => (user?.role !== "teacher" ? <TeacherOnly title="Duyệt điểm" /> : <PageBody {...props} />)}</WithSession>;
}

function PageBody({ params }: PageProps<"/reviews/[id]">) {
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải ca chấm" />}>
      <Review params={params} />
    </Suspense>
  );
}

async function Review({ params }: { params: PageProps<"/reviews/[id]">["params"] }) {
  const { id } = await params;
  if (!/^[1-9][0-9]{0,9}$/.test(id)) notFound();
  const result = await loadDemoAnswer(Number(id));
  if ("error" in result) {
    if (result.status === 404) notFound();
    return <DemoDataError message={result.error} status={result.status} />;
  }
  if (result.data.skill !== "writing") notFound();
  return <ReviewSession item={toReviewCase(result.data)} />;
}
