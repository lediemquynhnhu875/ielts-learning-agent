import { WithSession } from "@/components/with-session";
import { TeacherOnly } from "@/components/teacher-only";
import { PageHeader, Panel } from "@/components/ui";
import { ReportList } from "@/features/reviews/report-list";
import { mockReports } from "@/mock-data/reports";

export default function Page() {
  return <WithSession>{(user) => (user?.role !== "teacher" ? <TeacherOnly title="Câu bị báo sai" /> : <PageBody />)}</WithSession>;
}

function PageBody() {
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Câu bị báo sai" subtitle="Người học báo đáp án sai. Giữ câu nếu báo nhầm, loại câu nếu đáp án hoặc bằng chứng có lỗi." />
      <Panel>
        <ReportList reports={mockReports} />
      </Panel>
    </div>
  );
}
