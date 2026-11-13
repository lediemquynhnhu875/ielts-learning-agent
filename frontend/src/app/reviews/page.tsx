import Link from "next/link";
import { ChevronRightIcon } from "@/components/icons";
import { TeacherOnly } from "@/components/teacher-only";
import { PageHeader, Panel, SkillTile } from "@/components/ui";
import { formatBand, formatDateTime } from "@/lib/format";
import { reviewCases } from "@/mock-data/reviews";
import { mockSession } from "@/mock-data/session";

/** Hàng đợi duyệt điểm (UC03, ui-rules #6): ca Writing/Speaking hai giám khảo lệch hoặc dẫn chứng chưa qua kiểm tra. */
export default function Page() {
  if (mockSession?.role !== "teacher") return <TeacherOnly title="Duyệt điểm" />;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Duyệt điểm" subtitle={`${reviewCases.length} ca đang chờ, cũ nhất trước. Người học đang thấy điểm "Chờ giáo viên".`} />
      <Panel>
        <ul className="flex flex-col gap-2">
          {[...reviewCases]
            .sort((a, b) => a.submittedAt.localeCompare(b.submittedAt))
            .map((c) => (
              <li key={c.id}>
                <Link
                  href={`/reviews/${c.id}`}
                  className="glass-card flex flex-wrap items-center gap-3 rounded-[20px] px-4 py-3 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
                >
                  <SkillTile skill={c.skill} size={40} />
                  <div className="min-w-0 flex-1">
                    <b className="block truncate">{c.title}</b>
                    <span className="text-sm text-muted">
                      {c.learner} · {formatDateTime(c.submittedAt)}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {c.criteria
                      .filter((r) => r.a !== null && r.b !== null && Math.abs(r.a - r.b) >= 1)
                      .map((r) => (
                        <span key={r.code} className="rounded-full bg-status-rejected/15 px-2.5 py-0.5 text-xs font-semibold text-status-rejected-text">
                          {r.code}: A {formatBand(r.a)} · B {formatBand(r.b)}
                        </span>
                      ))}
                  </div>
                  <span className="text-sm text-muted">{c.reason}</span>
                  <ChevronRightIcon size={16} />
                </Link>
              </li>
            ))}
        </ul>
      </Panel>
    </div>
  );
}
