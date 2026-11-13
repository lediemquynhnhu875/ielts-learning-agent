import { Suspense } from "react";
import { loadDemoLearner, loadReviewQueue } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton } from "@/features/demo/states";
import { GuestHome } from "@/features/home/guest-home";
import { LearnerHome } from "@/features/home/learner-home";
import { TeacherHome } from "@/features/home/teacher-home";
import { mockSession, type SessionUser } from "@/mock-data/session";

export default function Page() {
  if (!mockSession) return <GuestHome />;
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải trang chủ" />}>
      {mockSession.role === "teacher" ? <Teacher user={mockSession} /> : <Learner user={mockSession} />}
    </Suspense>
  );
}

async function Learner({ user }: { user: SessionUser }) {
  const result = await loadDemoLearner();
  return "error" in result ? <DemoDataError message={result.error} status={result.status} /> : <LearnerHome user={user} learner={result.data} />;
}

async function Teacher({ user }: { user: SessionUser }) {
  const result = await loadReviewQueue();
  return "error" in result ? <DemoDataError message={result.error} status={result.status} /> : <TeacherHome user={user} queue={result.data} />;
}
