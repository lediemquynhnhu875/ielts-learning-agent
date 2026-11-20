import { WithSession } from "@/components/with-session";
import { Suspense } from "react";
import { TeacherOnly } from "@/components/teacher-only";
import { PageHeader, Panel } from "@/components/ui";
import { LearnerList } from "@/features/demo/learner-list";
import { loadAllLearners } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton, SyntheticSource } from "@/features/demo/states";

/** Danh sách học viên giả lập (synthetic_demo.learners) cho giáo viên. */
export default function Page() {
  return <WithSession>{(user) => (user?.role !== "teacher" ? <TeacherOnly title="Học viên" /> : <PageBody />)}</WithSession>;
}

function PageBody() {
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải học viên" />}>
      <Learners />
    </Suspense>
  );
}

async function Learners() {
  const result = await loadAllLearners();
  if ("error" in result) return <DemoDataError message={result.error} status={result.status} />;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Học viên"
        subtitle="Band ước lượng từng kỹ năng, mục tiêu, ngày thi và số bài đã ghi hồ sơ. Bấm mã học viên để xem hồ sơ."
        aside={<SyntheticSource />}
      />
      <Panel>
        <LearnerList items={result.data.items} />
      </Panel>
    </div>
  );
}
