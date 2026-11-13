import { GuestHome } from "@/features/home/guest-home";
import { LearnerHome } from "@/features/home/learner-home";
import { TeacherHome } from "@/features/home/teacher-home";
import { mockSession } from "@/mock-data/session";

export default function Page() {
  if (mockSession?.role === "teacher") return <TeacherHome user={mockSession} />;
  if (mockSession) return <LearnerHome user={mockSession} />;
  return <GuestHome />;
}
