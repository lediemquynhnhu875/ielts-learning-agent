import { WithSession } from "@/components/with-session";
import { LearnerOnly } from "@/components/learner-only";
import { MockTestBank } from "@/features/exercise-bank/mock-test-bank";

/** Thi thử: danh sách bài Reading/Listening, chỉ cho người học (giáo viên và người chưa đăng nhập thấy LearnerOnly). */
export default function Page() {
  return <WithSession>{(user) => (user?.role !== "learner" ? <LearnerOnly /> : <PageBody />)}</WithSession>;
}

function PageBody() {
  return <MockTestBank />;
}
