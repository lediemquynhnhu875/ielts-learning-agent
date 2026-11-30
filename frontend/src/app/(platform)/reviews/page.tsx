import { WithSession } from "@/components/with-session";
import { Suspense } from "react";
import { TeacherOnly } from "@/components/teacher-only";
import { PageHeader, Panel } from "@/components/ui";
import { loadReviewQueue } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton, SyntheticSource } from "@/features/demo/states";
import { ReviewQueue } from "@/features/reviews/review-queue";

/** Hàng đợi duyệt điểm (UC03, ui-rules #6), đọc từ PostgreSQL (synthetic_demo). */
export default function Page() {
  return <WithSession>{(user) => (user?.role !== "teacher" ? <TeacherOnly title="Duyệt điểm" /> : <PageBody />)}</WithSession>;
}

function PageBody() {
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải hàng đợi" />}>
      <Queue />
    </Suspense>
  );
}

async function Queue() {
  const result = await loadReviewQueue();
  if ("error" in result) return <DemoDataError message={result.error} status={result.status} />;
  const { total, items } = result.data;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Duyệt điểm"
        subtitle={`${total} bài Writing có band model độc lập lệch quá ngưỡng so với band kịch bản; cần giáo viên kiểm tra.`}
        aside={<SyntheticSource />}
      />
      <Panel>
        <ReviewQueue items={items} />
      </Panel>
    </div>
  );
}
