import Link from "next/link";
import { Highlighted } from "@/components/highlighted";
import { ChevronLeftIcon } from "@/components/icons";
import { BandValue, EstimateNote, Panel, SkillTile } from "@/components/ui";
import type { DemoAnswer, DemoError, DemoGeneration } from "@/lib/api/demo";
import { formatBand } from "@/lib/format";
import { mockSession } from "@/mock-data/session";
import { answerTitle, errorLabel, learnerLabel } from "./labels";
import { SyntheticSource } from "./states";

const CRITERION_ORDER = ["TR", "CC", "LR", "GRA", "FC"];

function groupByCriterion(errors: DemoError[]) {
  const groups = new Map<string, DemoError[]>();
  for (const error of errors) {
    const key = error.criterion ?? "Khác";
    groups.set(key, [...(groups.get(key) ?? []), error]);
  }
  const rank = (code: string) => (CRITERION_ORDER.includes(code) ? CRITERION_ORDER.indexOf(code) : CRITERION_ORDER.length);
  return [...groups].sort(([a], [b]) => rank(a) - rank(b));
}

/**
 * Một bài làm đã ghi vào hồ sơ (UC07: mọi điểm yếu truy được về bài làm cụ thể). Lỗi đã cài được tô trong bài;
 * cờ "chưa kiểm chứng" (không có câu trích) hiện riêng, không tính là điểm yếu.
 */
export function AnswerView({ answer }: { answer: DemoAnswer }) {
  const verified = answer.errors.filter((e) => e.verified);
  const unverified = answer.errors.filter((e) => !e.verified);
  const snippets = verified.map((e) => e.snippet).filter(Boolean);
  const errorsOf = (partId: string) => verified.filter((e) => e.part_id === partId).map((e) => e.snippet);
  const teacher = mockSession?.role === "teacher";
  const back = teacher ? { href: "/answers", label: "Về danh sách bài làm" } : { href: "/stats", label: "Về trang Tiến độ" };

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center gap-4 px-1">
        <Link href={back.href} aria-label={back.label} className="glass grid size-11 place-items-center rounded-full focus-visible:outline-2 focus-visible:outline-navy">
          <ChevronLeftIcon size={18} />
        </Link>
        <SkillTile skill={answer.skill} size={44} />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[26px] font-extrabold tracking-tight">{answerTitle(answer)}</h1>
          <p className="text-sm text-muted">
            {learnerLabel(answer.learner_id)} · {answer.word_count ?? "—"} từ · {verified.length} lỗi đã ghi
          </p>
        </div>
        <div className="flex gap-3">
          <BandBox label="Band kịch bản" band={answer.target_band} />
          <BandBox label="Model độc lập" band={answer.estimated_band} reason="Không áp dụng" />
        </div>
      </header>
      <div className="-mt-2 flex flex-col gap-1 px-2">
        <SyntheticSource learnerId={answer.learner_id ?? undefined} />
        {answer.review_required && (
          <p className="text-sm font-semibold text-status-rejected-text">
            Model độc lập lệch {formatBand(Math.abs(answer.band_drift ?? 0))} band so với kịch bản (ngưỡng {formatBand(answer.max_band_drift)}): chờ giáo viên.
          </p>
        )}
        <EstimateNote />
      </div>

      <div className="grid grid-cols-1 items-start gap-5 min-[1150px]:grid-cols-[minmax(0,1fr)_400px]">
        <Panel title={answer.skill === "speaking" ? "Transcript" : "Bài viết"} className="glass-paper">
          {answer.parts.length ? (
            <ol className="flex flex-col gap-3">
              {answer.parts.map((part) => (
                <li key={part.id}>
                  <span className="text-xs font-semibold uppercase text-muted">{part.id}</span>
                  <Highlighted text={part.text} quotes={errorsOf(part.id)} />
                </li>
              ))}
            </ol>
          ) : (
            <Highlighted text={answer.text} quotes={snippets} />
          )}
        </Panel>

        <div className="flex flex-col gap-5">
          {answer.criteria.length > 0 && (
            <Panel title="Band theo tiêu chí">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-muted">
                    <th className="py-1 font-semibold">Tiêu chí</th>
                    <th className="w-16 py-1 text-right font-semibold">Kịch bản</th>
                    <th className="w-14 py-1 text-right font-semibold">Model</th>
                  </tr>
                </thead>
                <tbody>
                  {answer.criteria.map((c) => (
                    <tr key={c.code} className="border-t border-navy/10 align-top">
                      <td className="py-2">
                        <b>{c.name}</b>
                        {c.model_rationale && <p className="mt-0.5 text-xs text-muted">{c.model_rationale}</p>}
                      </td>
                      <td className="py-2 text-right tabular-nums">{formatBand(c.profile_band)}</td>
                      <td className={`py-2 text-right tabular-nums ${c.disputed ? "font-bold text-status-rejected-text" : ""}`}>{formatBand(c.model_band)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {answer.evaluator_model && <p className="mt-2 text-xs text-muted">Model độc lập: {answer.evaluator_model}</p>}
            </Panel>
          )}

          <Panel title="Lỗi đã ghi vào hồ sơ">
            {verified.length ? (
              <ul className="flex flex-col gap-3">
                {groupByCriterion(verified).map(([criterion, errors]) => (
                  <li key={criterion}>
                    <b className="text-sm">{criterion}</b>
                    <ul className="mt-1 flex flex-col gap-1">
                      {errors.map((e, i) => (
                        <li key={`${e.code}-${i}`} className="flex flex-wrap gap-x-2 text-sm">
                          <span className="font-semibold">{errorLabel(e.code)}</span>
                          {e.snippet && <span className="italic text-muted">“{e.snippet}”</span>}
                          {e.part_id && <span className="text-xs text-muted">{e.part_id}</span>}
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">Không có lỗi nào.</p>
            )}
            {unverified.length > 0 && (
              <p className="mt-3 text-xs text-muted">
                Cờ chưa kiểm chứng (không tính là điểm yếu): {[...new Set(unverified.map((e) => errorLabel(e.code)))].join(", ")}.
              </p>
            )}
          </Panel>

          {answer.generation && <GenerationPanel generation={answer.generation} />}
        </div>
      </div>
    </div>
  );
}

function BandBox({ label, band, reason }: { label: string; band: number | null; reason?: string }) {
  return (
    <div className="glass-card flex flex-col items-center rounded-[18px] px-4 py-2">
      <span className="text-xs font-semibold text-muted">{label}</span>
      <BandValue band={band} reason={reason} className="text-2xl leading-none" />
    </div>
  );
}

/** Nguồn sinh: ô kịch bản và các lượt chạy, lượt bị loại kèm lý do của validator. */
function GenerationPanel({ generation }: { generation: DemoGeneration }) {
  const planned = (generation.plan as { language?: Record<string, number> }).language ?? {};
  return (
    <Panel title="Nguồn sinh">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <div>
          <dt className="text-xs text-muted">Ô kịch bản</dt>
          <dd className="font-semibold">{generation.cell_id ?? "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Band nhắm tới</dt>
          <dd className="font-semibold tabular-nums">{formatBand(generation.intended_band)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Chế độ hồ sơ</dt>
          <dd className="font-semibold">{generation.learner_profile_mode ?? "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Số từ mục tiêu</dt>
          <dd className="font-semibold tabular-nums">{generation.target_words ?? "—"}</dd>
        </div>
      </dl>
      {Object.keys(planned).length > 0 && (
        <p className="mt-3 text-sm">
          <span className="text-muted">Kế hoạch cài lỗi: </span>
          {Object.entries(planned)
            .map(([code, n]) => `${errorLabel(code)} ×${n}`)
            .join(", ")}
        </p>
      )}
      <h3 className="mb-1.5 mt-4 text-sm font-bold">Lượt chạy ({generation.attempts.length})</h3>
      <ol className="flex flex-col gap-2">
        {generation.attempts.map((a) => (
          <li key={a.attempt ?? 0} className="rounded-[14px] bg-white/60 px-3 py-2 text-sm">
            <div className="flex flex-wrap items-center gap-x-3">
              <b>Lượt {a.attempt}</b>
              <span className={a.status === "ok" ? "font-semibold text-status-correct-text" : "font-semibold text-status-rejected-text"}>
                {a.status === "ok" ? "Hợp lệ" : "Bị loại"}
              </span>
              <span className="text-xs text-muted tabular-nums">
                {a.latency_s ?? "—"} giây · {a.tokens_in ?? 0}/{a.tokens_out ?? 0} token
              </span>
            </div>
            {a.errors.length > 0 && (
              <ul className="mt-1 list-disc pl-5 text-xs text-muted">
                {a.errors.map((e, i) => (
                  <li key={i}>{e}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
      {generation.attempts[0]?.model && <p className="mt-2 text-xs text-muted">Model sinh: {generation.attempts[0].model}</p>}
    </Panel>
  );
}
