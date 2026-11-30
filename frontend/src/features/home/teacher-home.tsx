import Link from "next/link";
import { ChevronRightIcon } from "@/components/icons";
import { PageHeader, Panel, PillLink } from "@/components/ui";
import { StatusMark } from "@/features/exercise-bank/components/status-chip";
import { statusCounts } from "@/mock-data/exercises";
import { mockReports } from "@/mock-data/reports";
import { ReviewQueue } from "@/features/reviews/review-queue";
import type { DemoAnswerSummary } from "@/lib/api/demo";
import type { SessionUser } from "@/mock-data/session";
import { statusLabel, type ExerciseStatus } from "@/mock-data/types";

/** Trang chủ giáo viên: việc đang chờ (UC03 duyệt điểm, UC05 câu bị báo sai) và trạng thái kho. */
export function TeacherHome({ user, queue }: { user: SessionUser; queue: { total: number; items: DemoAnswerSummary[] } }) {
  const counts = statusCounts();
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={`Chào ${user.name}`} subtitle="Các việc đang chờ giáo viên xử lý" />

      <section aria-label="Việc đang chờ" className="grid gap-3 sm:grid-cols-3">
        <Counter href="/reviews" value={queue.total} label="Ca chờ duyệt điểm" hint="Band model độc lập lệch quá ngưỡng (PostgreSQL)" />
        <Counter href="/reports" value={mockReports.length} label="Câu bị báo sai" hint="Đang tạm loại khỏi thống kê điểm" />
        <Counter href="/exercises" value={counts.spare} label="Bài dự phòng" hint="Chưa phát cho người học" />
      </section>

      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel
          title="Hàng đợi duyệt điểm"
          action={
            <Link href="/reviews" className="inline-flex items-center gap-1 text-sm font-semibold text-navy hover:underline">
              Mở hàng đợi <ChevronRightIcon size={14} />
            </Link>
          }
        >
          <ReviewQueue items={queue.items} limit={5} />
        </Panel>

        <Panel title="Trạng thái kho">
          <ul className="flex flex-col gap-2">
            {(Object.keys(counts) as ExerciseStatus[]).map((status) => (
              <li key={status} className="flex items-center gap-2.5">
                <StatusMark status={status} />
                <span className="flex-1">{statusLabel[status]}</span>
                <b className="tabular-nums">{counts[status]}</b>
              </li>
            ))}
          </ul>
          <div className="mt-4">
            <PillLink href="/exercises" tone="glass">
              Mở Kho đề
            </PillLink>
          </div>
        </Panel>
      </div>
    </div>
  );
}

function Counter({ href, value, label, hint }: { href: string; value: number; label: string; hint: string }) {
  return (
    <Link href={href} className="glass-card flex flex-col gap-1 rounded-[22px] px-5 py-4 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy">
      <span className="text-[34px] font-extrabold leading-none tabular-nums">{value}</span>
      <b>{label}</b>
      <span className="text-xs text-muted">{hint}</span>
    </Link>
  );
}
