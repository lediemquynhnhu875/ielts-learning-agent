import { WithSession } from "@/components/with-session";
import { Suspense } from "react";
import { PageHeader, PillLink } from "@/components/ui";
import { LearnerSettings } from "@/features/account/learner-settings";
import { TeacherSettings } from "@/features/account/teacher-settings";
import { loadDemoLearner } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton } from "@/features/demo/states";
import { roleLabel, type SessionUser } from "@/mock-data/session";

export default function Page() {
  return <WithSession>{(user) => <PageBody user={user} />}</WithSession>;
}

function PageBody({ user }: { user: SessionUser | null }) {
  if (!user)
    return (
      <PageHeader
        title="Cài đặt"
        subtitle="Đăng nhập để đặt mục tiêu, lịch học và quyền riêng tư."
        aside={<PillLink href="/login">Đăng nhập</PillLink>}
      />
    );
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Cài đặt" subtitle={`${user.name} · ${roleLabel[user.role]}`} />
      {user.role === "learner" ? (
        <Suspense fallback={<DemoSkeleton label="Đang tải hồ sơ" />}>
          <Learner />
        </Suspense>
      ) : (
        <Suspense fallback={<DemoSkeleton label="Đang tải cấu hình" />}>
          <TeacherSettings />
        </Suspense>
      )}
    </div>
  );
}

/** Cùng hồ sơ PostgreSQL với trang chủ và Thống kê. */
async function Learner() {
  const result = await loadDemoLearner();
  return "error" in result ? <DemoDataError message={result.error} status={result.status} /> : <LearnerSettings learner={result.data} />;
}
