import { TeacherOnly } from "@/components/teacher-only";
import { PageHeader, Panel } from "@/components/ui";
import { ReportList } from "@/features/reviews/report-list";
import { mockReports } from "@/mock-data/reports";
import { mockSession } from "@/mock-data/session";

export default function Page() {
  if (mockSession?.role !== "teacher") return <TeacherOnly title="Câu bị báo sai" />;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Câu bị báo sai" subtitle="Người học báo đáp án sai. Giữ câu nếu báo nhầm, loại câu nếu đáp án hoặc bằng chứng có lỗi." />
      <Panel>
        <ReportList reports={mockReports} />
      </Panel>
    </div>
  );
}
