import { WithSession } from "@/components/with-session";
import { Suspense } from "react";
import { TeacherOnly } from "@/components/teacher-only";
import { PageHeader, Panel } from "@/components/ui";
import { AnswerList } from "@/features/demo/answer-list";
import { loadAllAnswers } from "@/features/demo/load";
import { DemoDataError, DemoSkeleton, SyntheticSource } from "@/features/demo/states";

/** Toàn bộ bài làm sinh (synthetic_demo.answers) cho giáo viên. */
export default function Page() {
  return <WithSession>{(user) => (user?.role !== "teacher" ? <TeacherOnly title="Bài làm" /> : <PageBody />)}</WithSession>;
}

function PageBody() {
  return (
    <Suspense fallback={<DemoSkeleton label="Đang tải bài làm" />}>
      <Answers />
    </Suspense>
  );
}

async function Answers() {
  const result = await loadAllAnswers();
  if ("error" in result) return <DemoDataError message={result.error} status={result.status} />;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Bài làm"
        subtitle="Bài Writing và Speaking đã ghi hồ sơ, kèm lỗi đã cài, band kịch bản và band model độc lập. Bấm để xem bài và nguồn sinh."
        aside={<SyntheticSource />}
      />
      <Panel>
        <AnswerList items={result.data.items} />
      </Panel>
    </div>
  );
}
