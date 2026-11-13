import Link from "next/link";
import {
  BandValue,
  EstimateNote,
  PageHeader,
  Panel,
  RatioBar,
  ScoreChip,
  SkillTile,
} from "@/components/ui";
import {
  answerHref,
  answerTitle,
  errorLabel,
  practiceHref,
} from "@/features/demo/labels";
import { SyntheticSource } from "@/features/demo/states";
import type { DemoAnswer, DemoLearner } from "@/lib/api/demo";
import { formatBand, formatDate } from "@/lib/format";
import { questionTypeAccuracy, weekPlan } from "@/mock-data/learner";
import { skillLabel, type Skill } from "@/mock-data/types";
import { WeekPlan } from "./plan";

const SKILLS: Skill[] = ["listening", "reading", "writing", "speaking"];

/**
 * Tiến độ người học (UC07) và kế hoạch tuần (UC06). Hồ sơ, band, bài làm và lỗi đọc từ PostgreSQL
 * (synthetic_demo). Dữ liệu sinh không có mốc thời gian từng bài nên không vẽ đường xu hướng;
 * tỉ lệ đúng Reading/Listening và kế hoạch tuần vẫn là dữ liệu mẫu.
 */
export function LearnerStats({
  learner,
  latestWriting,
  title = "Tiến độ",
  teacher = false,
}: {
  learner: DemoLearner;
  latestWriting: DemoAnswer | null;
  title?: string;
  /** Giáo viên xem hồ sơ học viên: bỏ kế hoạch tuần mẫu. */
  teacher?: boolean;
}) {
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title={title}
        subtitle={
          <>
            Band ước lượng từng kỹ năng so với mục tiêu{" "}
            {formatBand(learner.target_band)}. Bấm một bài để xem lỗi đã ghi.
          </>
        }
        aside={
          <div className="glass-card flex flex-col items-center rounded-[22px] px-6 py-3">
            <span className="text-xs font-semibold text-muted">
              Điểm ước lượng
            </span>
            <BandValue
              band={learner.overall_band}
              className="text-[34px] leading-none"
            />
          </div>
        }
      />
      <div className="-mt-2 flex flex-col gap-1 px-2">
        <SyntheticSource learnerId={learner.learner_id} />
        <EstimateNote />
      </div>

      <Panel title="Hồ sơ người học">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
          <Fact label="Tuổi" value={learner.age ?? "—"} />
          <Fact
            label="Số năm học tiếng Anh"
            value={learner.years_english ?? "—"}
          />
          <Fact
            label="Giờ học mỗi tuần"
            value={learner.hours_per_week ?? "—"}
          />
          <Fact label="Ngày nghỉ mỗi tuần" value={learner.rest_days ?? "—"} />
          <Fact
            label="Ngày thi"
            value={
              learner.exam_date ? formatDate(learner.exam_date) : "Chưa khai"
            }
          />
          <Fact
            label="Tham gia"
            value={learner.joined_at ? formatDate(learner.joined_at) : "—"}
          />
          <Fact
            label="Kiểm tra đầu vào"
            value={
              learner.placement_at
                ? formatDate(learner.placement_at)
                : "Chưa làm"
            }
          />
          <Fact label="Bài đã ghi hồ sơ" value={learner.answers.length} />
        </dl>
        {learner.weaknesses.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5 text-sm">
            <span className="text-muted">Điểm yếu khai trong hồ sơ:</span>
            {learner.weaknesses.map((code) => (
              <span
                key={code}
                className="rounded-full bg-white/70 px-2.5 py-0.5 text-xs font-semibold"
              >
                {errorLabel(code)}
              </span>
            ))}
          </div>
        )}
      </Panel>

      <section
        aria-label="Band theo kỹ năng"
        className="grid gap-4 md:grid-cols-2"
      >
        {SKILLS.map((skill) => {
          const answers = learner.answers.filter((a) => a.skill === skill);
          return (
            <Panel key={skill} id={skill}>
              <div className="mb-2 flex items-center gap-2.5">
                <SkillTile skill={skill} size={32} />
                <h2 className="flex-1 text-lg font-bold">
                  {skillLabel[skill]}
                </h2>
                <BandValue
                  band={learner.bands[skill] ?? null}
                  reason="Chưa đủ dữ liệu"
                  className="text-2xl"
                />
              </div>
              {answers.length ? (
                <ul className="text-sm">
                  {answers.map((a) => (
                    <li
                      key={a.answer_id}
                      className="flex items-center gap-2 border-t border-navy/10 py-1.5"
                    >
                      <Link
                        href={answerHref(a.answer_id)}
                        className="min-w-0 flex-1 truncate hover:underline"
                      >
                        {answerTitle(a)}
                      </Link>
                      <span className="text-xs text-muted">
                        {a.error_count} lỗi
                      </span>
                      {a.review_required && <ScoreChip kind="pending" />}
                      <b className="w-8 text-right tabular-nums">
                        {formatBand(a.estimated_band)}
                      </b>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="rounded-[16px] bg-white/55 px-4 py-4 text-center text-sm text-muted">
                  Chưa có bài {skillLabel[skill]} trong hồ sơ
                </p>
              )}
            </Panel>
          );
        })}
      </section>

      <section aria-label="Chi tiết" className="grid gap-4 xl:grid-cols-2">
        <Panel title="Writing · tiêu chí bài gần nhất">
          {latestWriting ? (
            <>
              <p className="mb-2 text-sm text-muted">
                <Link
                  href={answerHref(latestWriting.answer_id)}
                  className="font-semibold text-navy hover:underline"
                >
                  {answerTitle(latestWriting)}
                </Link>
              </p>
              <CriteriaTable answer={latestWriting} />
            </>
          ) : (
            <p className="text-sm text-muted">Chưa có bài Writing.</p>
          )}
        </Panel>
        <Panel title="Speaking · tiêu chí bài gần nhất">
          <p className="text-sm text-muted">
            Chưa có bài Speaking gắn với người học này trong dữ liệu sinh.
          </p>
        </Panel>
        <Panel title="Reading · tỉ lệ đúng theo dạng câu (mẫu giả lập)">
          <Accuracy rows={questionTypeAccuracy.reading} skill="Reading" />
        </Panel>
        <Panel title="Listening · tỉ lệ đúng theo dạng câu (mẫu giả lập)">
          <Accuracy rows={questionTypeAccuracy.listening} skill="Listening" />
        </Panel>
      </section>

      <Panel title="Điểm yếu đang theo dõi" id="weaknesses">
        <p className="mb-3 text-sm text-muted">
          Ghi theo 3 tầng: kỹ năng → tiêu chí → lỗi cụ thể, gộp từ các bài đã
          lưu. Mỗi mục mở được bài làm minh họa.
        </p>
        {learner.error_summary.length ? (
          <ol className="grid gap-3 md:grid-cols-2">
            {learner.error_summary.map((w) => (
              <li
                key={w.code}
                className="glass-card flex flex-col gap-1 rounded-[20px] px-4 py-3"
              >
                <div className="flex items-center gap-2">
                  <SkillTile skill={w.skill} size={28} />
                  <b className="flex-1">
                    {skillLabel[w.skill]} → {w.criterion ?? "—"} →{" "}
                    {errorLabel(w.code)}
                  </b>
                  <span className="text-xs font-semibold text-muted">
                    {w.count} lần
                  </span>
                </div>
                {w.example && (
                  <p className="text-sm italic">“{w.example.snippet}”</p>
                )}
                <div className="flex flex-wrap gap-x-4 text-sm font-semibold">
                  <Link
                    href={practiceHref(w.skill)}
                    className="text-navy hover:underline"
                  >
                    Luyện {skillLabel[w.skill]}
                  </Link>
                  {w.example && (
                    <Link
                      href={answerHref(w.example.answer_id)}
                      className="text-muted hover:underline"
                    >
                      Bài minh họa #{w.example.answer_id}
                    </Link>
                  )}
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-sm text-muted">Chưa ghi nhận lỗi nào.</p>
        )}
      </Panel>

      {!teacher && (
        <Panel title="Kế hoạch tuần này (mẫu giả lập)" id="plan">
          <p className="mb-3 text-sm text-muted">
            Agent lập kế hoạch chưa đọc hồ sơ ở trên; đây là kế hoạch mẫu. Đổi
            thời lượng học hoặc ngày nghỉ ở{" "}
            <Link
              href="/settings"
              className="font-semibold text-navy hover:underline"
            >
              Cài đặt
            </Link>
            .
          </p>
          <WeekPlan days={weekPlan} />
        </Panel>
      )}
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

/** Band theo tiêu chí của hai nguồn; cột "Điểm" là band model độc lập backend trả, chờ giáo viên nếu lệch quá ngưỡng. */
function CriteriaTable({ answer }: { answer: DemoAnswer }) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-muted">
          <th className="py-1 font-semibold">Tiêu chí</th>
          <th className="w-16 py-1 text-right font-semibold">Kịch bản</th>
          <th className="w-14 py-1 text-right font-semibold">Model</th>
          <th className="w-16 py-1 text-right font-semibold">Điểm</th>
        </tr>
      </thead>
      <tbody>
        {answer.criteria.map((row) => {
          const pending = answer.review_required && row.disputed;
          return (
            <tr key={row.code} className="border-t border-navy/10">
              <td className="py-2">
                <span className="font-semibold">{row.name}</span>
                {pending && (
                  <div className="mt-0.5">
                    <ScoreChip kind="pending" />
                  </div>
                )}
              </td>
              <td className="py-2 text-right tabular-nums">
                {formatBand(row.profile_band)}
              </td>
              <td className="py-2 text-right tabular-nums">
                {formatBand(row.model_band)}
              </td>
              <td className="py-2 text-right">
                <BandValue
                  band={pending ? null : row.model_band}
                  reason="Chờ giáo viên"
                />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Accuracy({
  rows,
  skill,
}: {
  rows: { type: string; correct: number; total: number }[];
  skill: string;
}) {
  return (
    <ul className="flex flex-col gap-2.5">
      {[...rows]
        .sort((a, b) => a.correct / a.total - b.correct / b.total)
        .map((row) => (
          <li key={row.type}>
            <div className="mb-1 flex justify-between text-sm">
              <span className="font-semibold">{row.type}</span>
              <span className="text-muted tabular-nums">
                {row.correct}/{row.total} câu
              </span>
            </div>
            <RatioBar
              value={row.correct / row.total}
              label={`${skill} ${row.type}: tỉ lệ đúng`}
            />
          </li>
        ))}
    </ul>
  );
}
