import { notFound } from "next/navigation";
import { Suspense } from "react";
import { TeacherOnly } from "@/components/teacher-only";
import { loadDemoLearnerStats } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton } from "@/features/demo/states";
import { LearnerStats } from "@/features/learner/learner-stats";
import { mockSession } from "@/mock-data/session";

/** Hồ sơ một học viên (giáo viên xem): cùng màn Tiến độ của người học, bỏ kế hoạch mẫu. */
export default function Page({ params }: PageProps<"/learners/[id]">) {
  if (mockSession?.role !== "teacher") return <TeacherOnly title="Học viên" />;
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải hồ sơ" />}>
      <Learner params={params} />
    </Suspense>
  );
}

async function Learner({ params }: { params: PageProps<"/learners/[id]">["params"] }) {
  const { id } = await params;
  if (!/^[A-Za-z0-9_-]{1,40}$/.test(id)) notFound();
  const result = await loadDemoLearnerStats(id);
  if ("error" in result) {
    if (result.status === 404) notFound();
    return <DemoDataError message={result.error} status={result.status} />;
  }
  return <LearnerStats {...result.data} title={`Học viên ${id}`} teacher />;
}
