import Link from "next/link";
import { ChevronRightIcon } from "@/components/icons";
import { PageHeader, Panel, PillLink, SkillTile } from "@/components/ui";
import { StatusMark } from "@/features/exercise-bank/status-chip";
import { formatDateTime } from "@/lib/format";
import { statusCounts } from "@/mock-data/exercises";
import { mockReports } from "@/mock-data/reports";
import { reviewCases } from "@/mock-data/reviews";
import type { SessionUser } from "@/mock-data/session";
import { statusLabel, type ExerciseStatus } from "@/mock-data/types";

/** Trang chủ giáo viên: việc đang chờ (UC03 duyệt điểm, UC05 câu bị báo sai) và trạng thái kho. */
export function TeacherHome({ user }: { user: SessionUser }) {
  const counts = statusCounts();
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={`Chào ${user.name}`} subtitle="Các việc đang chờ giáo viên xử lý" />

      <section aria-label="Việc đang chờ" className="grid gap-3 sm:grid-cols-3">
        <Counter href="/reviews" value={reviewCases.length} label="Ca chờ duyệt điểm" hint="Hai giám khảo lệch hoặc dẫn chứng chưa qua kiểm tra" />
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
          <ul className="flex flex-col gap-2">
            {reviewCases.map((c) => (
              <li key={c.id}>
                <Link
                  href={`/reviews/${c.id}`}
                  className="glass-card flex items-center gap-3 rounded-[18px] px-4 py-3 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
                >
                  <SkillTile skill={c.skill} size={34} />
                  <div className="min-w-0 flex-1">
                    <b className="block truncate">{c.title}</b>
                    <span className="text-xs text-muted">
                      {c.learner} · {formatDateTime(c.submittedAt)} · {c.reason}
                    </span>
                  </div>
                  <ChevronRightIcon size={16} />
                </Link>
              </li>
            ))}
          </ul>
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
