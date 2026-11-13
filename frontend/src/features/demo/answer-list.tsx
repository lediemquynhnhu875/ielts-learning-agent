"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ChevronRightIcon } from "@/components/icons";
import { ScoreChip, SkillTile } from "@/components/ui";
import type { DemoAnswerSummary } from "@/lib/api/demo";
import { formatBand } from "@/lib/format";
import { answerHref, answerTitle, learnerLabel } from "./labels";

type SkillFilter = "all" | "writing" | "speaking";
type StatusFilter = "all" | "review";

/** Toàn bộ bài làm sinh (Writing và Speaking) cho giáo viên; lọc theo kỹ năng và trạng thái ở trình duyệt. */
export function AnswerList({ items }: { items: DemoAnswerSummary[] }) {
  const [skill, setSkill] = useState<SkillFilter>("all");
  const [status, setStatus] = useState<StatusFilter>("all");
  const shown = useMemo(
    () => items.filter((a) => (skill === "all" || a.skill === skill) && (status === "all" || a.review_required)),
    [items, skill, status],
  );
  const count = (s: SkillFilter) => items.filter((a) => s === "all" || a.skill === s).length;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-3">
        <Pills
          label="Lọc theo kỹ năng"
          value={skill}
          onChange={setSkill}
          options={[
            ["all", `Tất cả (${count("all")})`],
            ["writing", `Writing (${count("writing")})`],
            ["speaking", `Speaking (${count("speaking")})`],
          ]}
        />
        <Pills
          label="Lọc theo trạng thái"
          value={status}
          onChange={setStatus}
          options={[
            ["all", "Mọi trạng thái"],
            ["review", `Chờ duyệt (${items.filter((a) => a.review_required).length})`],
          ]}
        />
      </div>
      <ul className="flex flex-col gap-2">
        {shown.map((a) => (
          <li key={a.answer_id}>
            <Link
              href={answerHref(a.answer_id)}
              className="glass-card flex flex-wrap items-center gap-3 rounded-[18px] px-4 py-2.5 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
            >
              <SkillTile skill={a.skill} size={34} />
              <div className="min-w-0 flex-1">
                <b className="block truncate">
                  #{a.answer_id} · {answerTitle(a)}
                </b>
                <span className="text-xs text-muted">
                  {learnerLabel(a.learner_id)} · {a.word_count ?? "—"} từ · {a.error_count} lỗi đã cài
                </span>
              </div>
              {a.review_required && <ScoreChip kind="pending" />}
              <span className="text-sm tabular-nums text-muted">
                Kịch bản <b className="text-navy-deep">{formatBand(a.target_band)}</b> · Model{" "}
                <b className="text-navy-deep">{formatBand(a.estimated_band)}</b>
              </span>
              <ChevronRightIcon size={16} />
            </Link>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted" aria-live="polite">
        Đang hiện {shown.length}/{items.length} bài. Speaking sinh không có band model độc lập (hiện “—”).
      </p>
    </div>
  );
}

function Pills<T extends string>({ label, value, onChange, options }: { label: string; value: T; onChange: (v: T) => void; options: [T, string][] }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1 rounded-full bg-navy/10 p-1">
      {options.map(([key, text]) => (
        <button
          key={key}
          type="button"
          aria-pressed={value === key}
          onClick={() => onChange(key)}
          className={`rounded-full px-4 py-1.5 text-sm ${value === key ? "bg-cream font-semibold text-navy-deep shadow-sm" : "font-medium text-muted hover:text-navy-deep"}`}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
