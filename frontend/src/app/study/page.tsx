import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { StudyDashboard } from "@/features/study/study-dashboard";

export default function StudyPage() {
  return (
    <Suspense fallback={<section className="glass rounded-[32px] p-8 text-muted">Đang xác thực phiên đăng nhập…</section>}>
      <AuthenticatedStudy />
    </Suspense>
  );
}

async function AuthenticatedStudy() {
  const session = (await cookies()).get("study_session")?.value;
  if (!session) redirect("/login");

  const backend = process.env.STUDY_BACKEND_URL || "http://127.0.0.1:8766";
  let invalidSession = false;
  try {
    const response = await fetch(`${backend.replace(/\/+$/, "")}/api/me`, {
      headers: { cookie: `study_session=${session}` },
      cache: "no-store",
      signal: AbortSignal.timeout(5_000),
    });
    invalidSession = response.status === 401;
  } catch {
    // Keep backend connectivity errors visible in the dashboard; only a known
    // invalid session should send the user to login.
  }
  if (invalidSession) redirect("/login");

  return <StudyDashboard />;
}
