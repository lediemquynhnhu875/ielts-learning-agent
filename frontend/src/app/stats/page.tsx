import { WithSession } from "@/components/with-session";
import { Suspense } from "react";
import { PillLink, PageHeader } from "@/components/ui";
import { loadDemoLearnerStats, loadDemoStats } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton } from "@/features/demo/states";
import { LearnerStats } from "@/features/learner/learner-stats";
import { TeacherStats } from "@/features/reviews/teacher-stats";
import type { SessionUser } from "@/mock-data/session";

export default function Page() {
  return <WithSession>{(user) => <PageBody user={user} />}</WithSession>;
}

function PageBody({ user }: { user: SessionUser | null }) {
  if (!user)
    return (
      <PageHeader
        title="Thống kê"
        subtitle="Đăng nhập để xem tiến độ band, điểm yếu và kế hoạch học của bạn."
        aside={<PillLink href="/login">Đăng nhập</PillLink>}
      />
    );
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải thống kê" />}>{user.role === "teacher" ? <Teacher /> : <Learner />}</Suspense>
  );
}

async function Learner() {
  const result = await loadDemoLearnerStats();
  return "error" in result ? <DemoDataError message={result.error} status={result.status} /> : <LearnerStats {...result.data} />;
}

async function Teacher() {
  const result = await loadDemoStats();
  return "error" in result ? <DemoDataError message={result.error} status={result.status} /> : <TeacherStats stats={result.data} />;
}
