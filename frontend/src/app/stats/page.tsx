import { PillLink, PageHeader } from "@/components/ui";
import { LearnerStats } from "@/features/learner/learner-stats";
import { TeacherStats } from "@/features/reviews/teacher-stats";
import { mockSession } from "@/mock-data/session";

export default function Page() {
  if (mockSession?.role === "teacher") return <TeacherStats />;
  if (mockSession) return <LearnerStats />;
  return (
    <PageHeader
      title="Thống kê"
      subtitle="Đăng nhập để xem tiến độ band, điểm yếu và kế hoạch học của bạn."
      aside={<PillLink href="/login">Đăng nhập</PillLink>}
    />
  );
}
