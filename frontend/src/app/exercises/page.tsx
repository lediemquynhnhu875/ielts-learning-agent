import { WithSession } from "@/components/with-session";
import { AdminExerciseBank } from "@/features/exercise-bank/admin-exercise-bank";
import { LearnerExerciseBank } from "@/features/exercise-bank/learner-exercise-bank";
import type { SessionUser } from "@/mock-data/session";

export default function Page() {
  return <WithSession>{(user) => <PageBody user={user} />}</WithSession>;
}

function PageBody({ user }: { user: SessionUser | null }) {
  // Vai trò lấy theo tài khoản. Chưa đăng nhập: xem như người học nhưng không tạo bài.
  if (user?.role === "teacher") return <AdminExerciseBank />;
  return <LearnerExerciseBank canCreate={user !== null} />;
}
