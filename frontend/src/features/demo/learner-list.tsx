"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { SearchIcon } from "@/components/icons";
import type { DemoLearnerSummary } from "@/lib/api/demo";
import { formatBand, formatDate } from "@/lib/format";

type Filter = "all" | "answers" | "review";
const PAGE = 25;
const SKILLS = ["listening", "reading", "writing", "speaking"] as const;

/** Danh sách học viên giả lập cho giáo viên (200 người); lọc và tìm ở trình duyệt. */
export function LearnerList({ items }: { items: DemoLearnerSummary[] }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const counts = {
    all: items.length,
    answers: items.filter((l) => l.answer_count > 0).length,
    review: items.filter((l) => l.review_count > 0).length,
  };
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter(
      (l) =>
        (filter === "all" ||
          (filter === "answers" ? l.answer_count > 0 : l.review_count > 0)) &&
        (!q || l.learner_id.toLowerCase().includes(q)),
    );
  }, [items, filter, query]);

  const tabs: [Filter, string][] = [
    ["all", `Tất cả (${counts.all})`],
    ["answers", `Có bài làm (${counts.answers})`],
    ["review", `Có bài chờ duyệt (${counts.review})`],
  ];

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <div
          role="group"
          aria-label="Lọc học viên"
          className="flex flex-wrap gap-1 rounded-full bg-navy/10 p-1"
        >
          {tabs.map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={filter === key}
              onClick={() => {
                setFilter(key);
                setLimit(PAGE);
              }}
              className={`rounded-full px-4 py-1.5 text-sm ${filter === key ? "bg-cream font-semibold text-navy-deep shadow-sm" : "font-medium text-muted hover:text-navy-deep"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="flex min-w-[200px] flex-1 items-center gap-2 rounded-full bg-white/80 px-4 py-2 text-sm">
          <SearchIcon size={16} className="text-muted" />
          <span className="sr-only">Tìm mã học viên</span>
          <input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setLimit(PAGE);
            }}
            placeholder="Tìm mã học viên, ví dụ L-0027"
            className="w-full bg-transparent outline-none"
          />
        </label>
      </div>

      <div className="scroll-thin overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr className="text-left text-xs text-muted">
              <th className="py-2 font-semibold">Học viên</th>
              <th className="py-2 text-right font-semibold">Tổng</th>
              {SKILLS.map((s) => (
                <th
                  key={s}
                  className="py-2 text-right font-semibold capitalize"
                >
                  {s}
                </th>
              ))}
              <th className="py-2 text-right font-semibold">Mục tiêu</th>
              <th className="py-2 text-right font-semibold">Ngày thi</th>
              <th className="py-2 text-right font-semibold">Bài làm</th>
              <th className="py-2 text-right font-semibold">Chờ duyệt</th>
            </tr>
          </thead>
          <tbody>
            {shown.slice(0, limit).map((l) => (
              <tr
                key={l.learner_id}
                className="border-t border-navy/10 hover:bg-white/50"
              >
                <td className="py-2">
                  <Link
                    href={`/learners/${l.learner_id}`}
                    className="font-semibold text-navy hover:underline"
                  >
                    {l.learner_id}
                  </Link>
                </td>
                <td className="py-2 text-right font-bold tabular-nums">
                  {formatBand(l.overall_band)}
                </td>
                {SKILLS.map((s) => (
                  <td key={s} className="py-2 text-right tabular-nums">
                    {formatBand(l.bands[s] ?? null)}
                  </td>
                ))}
                <td className="py-2 text-right tabular-nums">
                  {formatBand(l.target_band)}
                </td>
                <td className="py-2 text-right tabular-nums">
                  {l.exam_date ? formatDate(l.exam_date) : "—"}
                </td>
                <td className="py-2 text-right tabular-nums">
                  {l.answer_count || "—"}
                </td>
                <td
                  className={`py-2 text-right tabular-nums ${l.review_count ? "font-semibold text-status-rejected-text" : ""}`}
                >
                  {l.review_count || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-xs text-muted" aria-live="polite">
          Đang hiện {Math.min(limit, shown.length)}/{shown.length} học viên
          {shown.length < items.length && ` (lọc từ ${items.length})`}.
        </p>
        {limit < shown.length && (
          <button
            type="button"
            onClick={() => setLimit((n) => n + PAGE)}
            className="rounded-full bg-white/80 px-4 py-1.5 text-sm font-semibold text-navy hover:bg-white"
          >
            Xem thêm {Math.min(PAGE, shown.length - limit)}
          </button>
        )}
      </div>
    </div>
  );
}
