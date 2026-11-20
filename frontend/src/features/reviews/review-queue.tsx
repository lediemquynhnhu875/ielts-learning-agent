import Link from "next/link";
import { ChevronRightIcon } from "@/components/icons";
import { SkillTile } from "@/components/ui";
import { answerTitle, learnerLabel, reviewReason } from "@/features/demo/labels";
import type { DemoAnswerSummary } from "@/lib/api/demo";
import { formatBand } from "@/lib/format";

/** Danh sách ca chờ duyệt (UC03) đọc từ synthetic_demo: bài Writing lệch band giữa kịch bản và model độc lập. */
export function ReviewQueue({ items, limit }: { items: DemoAnswerSummary[]; limit?: number }) {
  if (!items.length) return <p className="text-sm text-muted">Không có ca nào chờ duyệt.</p>;
  return (
    <ul className="flex flex-col gap-2">
      {items.slice(0, limit).map((c) => (
        <li key={c.answer_id}>
          <Link
            href={`/reviews/${c.answer_id}`}
            className="glass-card flex flex-wrap items-center gap-3 rounded-[20px] px-4 py-3 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
          >
            <SkillTile skill={c.skill} size={40} />
            <div className="min-w-0 flex-1">
              <b className="block truncate">{answerTitle(c)}</b>
              <span className="text-sm text-muted">
                {learnerLabel(c.learner_id)} · {c.word_count ?? "—"} từ · {c.error_count} lỗi đã cài
              </span>
            </div>
            <span className="rounded-full bg-status-rejected/15 px-2.5 py-0.5 text-xs font-semibold text-status-rejected-text">
              Kịch bản {formatBand(c.target_band)} · Model {formatBand(c.estimated_band)}
            </span>
            <span className="text-sm text-muted">{reviewReason(c)}</span>
            <ChevronRightIcon size={16} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
