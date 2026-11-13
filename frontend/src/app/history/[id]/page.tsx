import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AnswerView } from "@/features/demo/answer-view";
import { loadDemoAnswer } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton } from "@/features/demo/states";
import { getSession } from "@/lib/session/server";

/** Bài làm đã ghi hồ sơ (dữ liệu sinh trong PostgreSQL); điểm yếu ở trang chủ/Thống kê liên kết tới đây. */
export default function Page({ params }: PageProps<"/history/[id]">) {
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải bài làm" />}>
      <Answer params={params} />
    </Suspense>
  );
}

async function Answer({ params }: { params: PageProps<"/history/[id]">["params"] }) {
  const { id } = await params;
  if (!/^[1-9][0-9]{0,9}$/.test(id)) notFound();
  const result = await loadDemoAnswer(Number(id));
  if ("error" in result) {
    if (result.status === 404) notFound();
    return <DemoDataError message={result.error} status={result.status} />;
  }
  return <AnswerView answer={result.data} teacher={(await getSession())?.role === "teacher"} />;
}
