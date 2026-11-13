"use client";

import Link from "next/link";
import { useState } from "react";
import { ChevronLeftIcon } from "@/components/icons";
import { EstimateNote, Panel, SkillTile, pillClass } from "@/components/ui";
import { formatBand, formatDateTime } from "@/lib/format";
import type { ReviewCase } from "@/mock-data/reviews";
import { skillLabel } from "@/mock-data/types";

type Action = "approve" | "edit" | "reject";
const actionLabel: Record<Action, string> = { approve: "Duyệt", edit: "Sửa điểm", reject: "Từ chối" };
const BANDS = Array.from({ length: 19 }, (_, i) => i * 0.5);

/** Tô các câu trích của giám khảo trong bài làm; vị trí theo code point (ui-rules mục 2). */
function Highlighted({ text, quotes, active }: { text: string; quotes: string[]; active: string | null }) {
  const chars = Array.from(text);
  const marks = new Array<"" | "quote" | "active">(chars.length).fill("");
  for (const quote of quotes) {
    const at = text.indexOf(quote);
    if (at < 0) continue;
    const start = Array.from(text.slice(0, at)).length;
    for (let i = start; i < start + Array.from(quote).length; i++) marks[i] = quote === active ? "active" : marks[i] || "quote";
  }
  const parts: { text: string; mark: string }[] = [];
  chars.forEach((ch, i) => {
    const tail = parts.at(-1);
    if (tail && tail.mark === marks[i]) tail.text += ch;
    else parts.push({ text: ch, mark: marks[i] });
  });
  return (
    <p className="text-[16px] leading-relaxed">
      {parts.map((p, i) =>
        p.mark ? (
          <mark key={i} className={p.mark === "active" ? "rounded bg-orange px-0.5 text-navy-deep" : "rounded bg-orange/30 px-0.5 text-inherit"}>
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </p>
  );
}

/**
 * Màn duyệt điểm (UC03, ui-rules #6): bài làm, hai bản chấm ẩn tên model, dẫn chứng; giáo viên Duyệt,
 * Sửa điểm hoặc Từ chối. Điểm cuối do backend tính sau quyết định, client không tự tính (ui-rules mục 2).
 */
export function ReviewSession({ item }: { item: ReviewCase }) {
  const [action, setAction] = useState<Action>("approve");
  const [bands, setBands] = useState<Record<string, number>>({});
  const [note, setNote] = useState("");
  const [active, setActive] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [done, setDone] = useState<Action | null>(null);
  const [error, setError] = useState("");
  const disputed = item.criteria.filter((c) => c.a !== null && c.b !== null && Math.abs(c.a - c.b) >= 1).map((c) => c.code);
  const quotes = item.criteria.flatMap((c) => [c.evidenceA, c.evidenceB]);

  const submit = () => {
    if (action === "edit" && disputed.some((code) => bands[code] === undefined)) {
      setError(`Nhập band cho các tiêu chí đang lệch: ${disputed.join(", ")}.`);
      return;
    }
    if (action === "reject" && !note.trim()) {
      setError("Ghi lý do từ chối để người học và nhóm biết cần chấm lại phần nào.");
      return;
    }
    setError("");
    setConfirming(true);
  };

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center gap-4 px-1">
        <Link
          href="/reviews"
          aria-label="Về hàng đợi duyệt điểm"
          className="glass grid size-11 place-items-center rounded-full focus-visible:outline-2 focus-visible:outline-navy"
        >
          <ChevronLeftIcon size={18} />
        </Link>
        <SkillTile skill={item.skill} size={44} />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[26px] font-extrabold tracking-tight">{item.title}</h1>
          <p className="text-sm text-muted">
            {item.learner} · nộp {formatDateTime(item.submittedAt)} · {item.reason}
          </p>
        </div>
      </header>

      <div className="grid grid-cols-1 items-start gap-5 min-[1150px]:grid-cols-[minmax(0,1fr)_400px]">
        <div className="flex flex-col gap-5">
          <Panel title={item.skill === "speaking" ? "Transcript" : "Bài viết"} className="glass-paper">
            <Highlighted text={item.response} quotes={quotes} active={active} />
          </Panel>

          <Panel title="Hai bản chấm">
            <p className="mb-3 text-sm text-muted">Tên model đã ẩn. Bấm vào dẫn chứng để tô trong bài làm.</p>
            <ul className="flex flex-col gap-3">
              {item.criteria.map((c) => {
                const split = disputed.includes(c.code);
                return (
                  <li key={c.code} className="glass-card rounded-[20px] px-4 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <b className="flex-1">{c.name}</b>
                      {split && (
                        <span className="rounded-full bg-status-rejected/15 px-2.5 py-0.5 text-xs font-semibold text-status-rejected-text">
                          Lệch {Math.abs(c.a! - c.b!).toFixed(1)} band
                        </span>
                      )}
                    </div>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      {(["A", "B"] as const).map((role) => {
                        const band = role === "A" ? c.a : c.b;
                        const quote = role === "A" ? c.evidenceA : c.evidenceB;
                        const comment = role === "A" ? c.commentA : c.commentB;
                        return (
                          <div key={role} className="rounded-[14px] bg-white/60 px-3 py-2">
                            <div className="flex items-center justify-between text-sm">
                              <span className="font-semibold text-muted">Giám khảo {role}</span>
                              <b className="text-lg tabular-nums">{formatBand(band)}</b>
                            </div>
                            <p className="text-sm">{comment}</p>
                            <button
                              type="button"
                              onClick={() => setActive(active === quote ? null : quote)}
                              aria-pressed={active === quote}
                              className="mt-1 text-left text-sm italic text-navy underline decoration-navy/30 hover:decoration-navy"
                            >
                              “{quote}”
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </li>
                );
              })}
            </ul>
          </Panel>
        </div>

        <Panel title="Quyết định" className="min-[1150px]:sticky min-[1150px]:top-6">
          {done ? (
            <div className="flex flex-col items-start gap-3" aria-live="polite">
              <p className="font-semibold">
                {done === "reject" ? "Đã từ chối. Điểm chưa công bố, ca vẫn ở trạng thái chờ." : "Đã gửi quyết định. Backend công bố điểm cuối, người học thấy ghi chú \"Đã qua đối chiếu\"."}
              </p>
              <p className="text-xs text-muted">Giả lập: frontend chưa mở endpoint duyệt điểm vì backend chưa kiểm quyền.</p>
              <Link href="/reviews" className={pillClass("navy")}>
                Về hàng đợi
              </Link>
            </div>
          ) : (
            <div className="flex flex-col gap-4">
              <div role="radiogroup" aria-label="Quyết định" className="grid grid-cols-3 gap-1 rounded-full bg-white/60 p-1">
                {(Object.keys(actionLabel) as Action[]).map((a) => (
                  <button
                    key={a}
                    type="button"
                    role="radio"
                    aria-checked={action === a}
                    onClick={() => (setAction(a), setError(""))}
                    className={`min-h-10 rounded-full text-sm font-semibold focus-visible:outline-2 focus-visible:outline-navy ${action === a ? "bg-navy text-cream" : ""}`}
                  >
                    {actionLabel[a]}
                  </button>
                ))}
              </div>

              {action === "approve" && (
                <p className="text-sm text-muted">Chấp nhận khoảng điểm của hai giám khảo. Backend lấy mức giữa cho tiêu chí lệch và tính band tổng.</p>
              )}
              {action === "edit" && (
                <div className="flex flex-col gap-2">
                  <p className="text-sm text-muted">Nhập band của giáo viên; tiêu chí để trống giữ khoảng của A và B.</p>
                  {item.criteria.map((c) => (
                    <label key={c.code} className="flex items-center justify-between gap-3 text-sm font-semibold">
                      <span>
                        {c.code}
                        {disputed.includes(c.code) && <span className="text-status-rejected-text"> · bắt buộc</span>}
                      </span>
                      <select
                        value={bands[c.code] ?? ""}
                        onChange={(e) =>
                          setBands((current) => {
                            const rest = Object.fromEntries(Object.entries(current).filter(([code]) => code !== c.code));
                            return e.target.value === "" ? rest : { ...rest, [c.code]: Number(e.target.value) };
                          })
                        }
                        className="min-h-10 w-40 rounded-[12px] border border-white bg-white/85 px-2 font-normal"
                      >
                        <option value="">A {formatBand(c.a)} · B {formatBand(c.b)}</option>
                        {BANDS.map((b) => (
                          <option key={b} value={b}>
                            {formatBand(b)}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
              )}
              {action === "reject" && <p className="text-sm text-muted">Không công bố điểm. Người học tiếp tục thấy &quot;Chờ giáo viên&quot;.</p>}

              <label className="flex flex-col gap-1.5 text-sm font-semibold">
                Ghi chú {action === "reject" ? "(bắt buộc)" : "(không bắt buộc)"}
                <textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  maxLength={2000}
                  rows={3}
                  className="rounded-[14px] border border-white bg-white/85 px-3 py-2 font-normal"
                />
              </label>
              {error && (
                <p role="alert" className="text-sm font-semibold text-status-rejected-text">
                  {error}
                </p>
              )}
              <button type="button" className={pillClass("navy")} onClick={submit}>
                {actionLabel[action]}
              </button>
              <EstimateNote />
            </div>
          )}
        </Panel>
      </div>

      {confirming && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-navy-deep/30 p-4 backdrop-blur-sm" role="presentation">
          <div role="dialog" aria-modal="true" aria-labelledby="confirm-title" className="glass-paper w-full max-w-md rounded-[26px] px-6 py-5">
            <h2 id="confirm-title" className="text-lg font-bold">
              {actionLabel[action]} ca chấm này?
            </h2>
            <p className="mt-2 text-sm text-muted">
              {action === "reject"
                ? "Điểm sẽ chưa được công bố."
                : `Điểm cuối do giáo viên công bố thay cho trung bình máy chấm và được ghi vào hồ sơ ${skillLabel[item.skill]} của người học.`}{" "}
              Sau khi gửi không sửa được.
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" autoFocus className={pillClass("glass")} onClick={() => setConfirming(false)}>
                Quay lại
              </button>
              <button type="button" className={pillClass("navy")} onClick={() => (setDone(action), setConfirming(false))}>
                Gửi quyết định
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
