import { PageHeader, Panel, RatioBar } from "@/components/ui";
import { statusCounts } from "@/mock-data/exercises";
import { mockReports } from "@/mock-data/reports";
import { disagreementStats, firstPassRate } from "@/mock-data/reviews";

/** Thống kê của giáo viên: tỉ lệ lệch A/B theo tiêu chí (UC03) và tỉ lệ qua kiểm chứng lần đầu (UC05). */
export function TeacherStats({ queueCount }: { queueCount: number | null }) {
  const counts = statusCounts();
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Thống kê" subtitle="Chất lượng chấm điểm và kho đề, dùng để hiệu chỉnh prompt giám khảo và agent sinh đề." />
      <section className="grid gap-3 sm:grid-cols-4">
        <Tile value={queueCount ?? "—"} label="Ca chờ duyệt" />
        <Tile value={mockReports.length} label="Câu bị báo sai" />
        <Tile value={counts.verified} label="Bài đã xác nhận" />
        <Tile value={firstPassRate.generated} label="Câu đã sinh" />
      </section>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Tỉ lệ hai giám khảo lệch từ 1 band">
          {(["writing", "speaking"] as const).map((skill) => (
            <div key={skill} className="mb-3 last:mb-0">
              <h3 className="mb-1.5 text-sm font-bold">
                {skill === "writing" ? "Writing" : "Speaking"} · {disagreementStats.find((s) => s.skill === skill)?.cases} bài
              </h3>
              <ul className="flex flex-col gap-2">
                {disagreementStats
                  .filter((s) => s.skill === skill)
                  .map((s) => (
                    <li key={s.criterion} className="grid grid-cols-[48px_1fr] items-center gap-2 text-sm">
                      <b>{s.criterion}</b>
                      <RatioBar value={s.rate} label={`${skill} ${s.criterion}: tỉ lệ lệch`} />
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </Panel>
        <Panel title="Câu qua kiểm chứng ngay lần đầu">
          <p className="mb-3 text-sm text-muted">Agent kiểm chứng tự giải không xem đáp án; câu khớp đáp án gốc ngay lần đầu.</p>
          <ul className="flex flex-col gap-3 text-sm">
            <li>
              <b>Reading</b>
              <RatioBar value={firstPassRate.reading} label="Reading: tỉ lệ qua lần đầu" />
            </li>
            <li>
              <b>Listening</b>
              <RatioBar value={firstPassRate.listening} label="Listening: tỉ lệ qua lần đầu" />
            </li>
          </ul>
        </Panel>
      </div>
      <p className="px-2 text-xs text-muted">Số liệu giả lập; backend chưa có API thống kê.</p>
    </div>
  );
}

function Tile({ value, label }: { value: number | string; label: string }) {
  return (
    <div className="glass-card rounded-[22px] px-5 py-4">
      <div className="text-[30px] font-extrabold leading-none tabular-nums">{value}</div>
      <div className="mt-1 text-sm font-semibold text-muted">{label}</div>
    </div>
  );
}
