import { WithSession } from "@/components/with-session";
import { Suspense } from "react";
import { PageHeader, Panel, PillLink } from "@/components/ui";
import { LearnerSettings } from "@/features/account/learner-settings";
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
        <Panel title="Tài khoản giáo viên">
          <p className="text-sm text-muted">
            Ngưỡng chuyển ca lên giáo viên: hai giám khảo lệch từ 1,0 band ở một tiêu chí, hoặc dẫn chứng chưa qua kiểm tra.
            Ngưỡng do backend cấu hình; giao diện chỉ hiển thị.
          </p>
        </Panel>
      )}
    </div>
  );
}

/** Cùng hồ sơ PostgreSQL với trang chủ và Thống kê. */
async function Learner() {
  const result = await loadDemoLearner();
  return "error" in result ? <DemoDataError message={result.error} status={result.status} /> : <LearnerSettings learner={result.data} />;
}
