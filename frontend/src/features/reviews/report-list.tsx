"use client";

import Link from "next/link";
import { useState } from "react";
import { pillClass } from "@/components/ui";
import type { QuestionReport } from "@/mock-data/reports";

type Decision = "kept" | "excluded";
const decisionLabel: Record<Decision, string> = { kept: "Đã giữ câu", excluded: "Đã loại câu" };

/**
 * Câu bị người học báo sai (UC05 8a): giáo viên giữ câu (báo nhầm) hoặc loại câu khỏi bài.
 * Backend chưa có endpoint `QUESTION_REPORT`: quyết định chỉ giữ trong trang.
 */
export function ReportList({ reports }: { reports: QuestionReport[] }) {
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [last, setLast] = useState("");
  const pending = reports.filter((r) => !decisions[r.id]).length;

  const decide = (report: QuestionReport, decision: Decision) => {
    setDecisions((d) => ({ ...d, [report.id]: decision }));
    setLast(`${decisionLabel[decision]} ${report.questionNumber} · ${report.exerciseTitle}`);
  };

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted" aria-live="polite">
        Còn {pending} câu chờ xử lý. Câu đang chờ được tạm loại khỏi thống kê điểm. {last && `${last}.`}
      </p>
      <ul className="flex flex-col gap-2">
        {reports.map((r) => {
          const decision = decisions[r.id];
          return (
            <li key={r.id} className="glass-card flex flex-wrap items-center gap-3 rounded-[20px] px-4 py-3">
              <span className="grid size-10 shrink-0 place-items-center rounded-[14px] bg-navy font-bold text-cream">{r.questionNumber}</span>
              <div className="min-w-0 flex-1">
                <b className="block">Câu {r.questionNumber}</b>
                <Link href={`/exercises/${r.exerciseId}`} className="text-sm text-muted hover:underline">
                  {r.exerciseTitle}
                </Link>
              </div>
              {decision ? (
                <span className="flex items-center gap-2 text-sm font-semibold">
                  {decisionLabel[decision]}
                  <button
                    type="button"
                    className="text-navy underline"
                    onClick={() => setDecisions((d) => Object.fromEntries(Object.entries(d).filter(([id]) => id !== r.id)))}
                  >
                    Hoàn tác
                  </button>
                </span>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <button type="button" className={pillClass("glass")} onClick={() => decide(r, "kept")}>
                    Giữ câu
                  </button>
                  <button type="button" className={pillClass("navy")} onClick={() => decide(r, "excluded")}>
                    Loại câu
                  </button>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
