import Link from "next/link";
import { ChevronRightIcon, TargetIcon } from "@/components/icons";
import { BandValue, EstimateNote, PageHeader, Panel, PillLink, SkillTile } from "@/components/ui";
import { answerHref, errorLabel, practiceHref } from "@/features/demo/labels";
import { SyntheticSource } from "@/features/demo/states";
import { TodayPlan } from "@/features/learner/plan";
import { ReviewCards } from "@/features/learner/review-cards";
import type { DemoLearner } from "@/lib/api/demo";
import { daysBetween, formatBand, formatDate } from "@/lib/format";
import { planToday, reviewCards, srsDueToday, weekPlan } from "@/mock-data/learner";
import type { SessionUser } from "@/mock-data/session";
import { skillLabel, type Skill } from "@/mock-data/types";

const SKILLS: Skill[] = ["listening", "reading", "writing", "speaking"];

const DIMENSION_LABELS: Record<string, string> = {
  task_response: "Task Response",
  coherence: "Coherence and Cohesion",
  lexical_resource: "Lexical Resource",
  grammar: "Grammatical Range and Accuracy",
};

/** Tiêu chí Writing thấp nhất trong hồ sơ (UC01 bước 7); hòa thì lấy theo thứ tự backend trả. */
export function weakestDimension(dimensions: Record<string, number | null>): string | null {
  const scored = Object.entries(dimensions).filter((entry): entry is [string, number] => entry[1] !== null);
  if (!scored.length) return null;
  const [key] = scored.reduce((low, cur) => (cur[1] < low[1] ? cur : low));
  return DIMENSION_LABELS[key] ?? key;
}

/**
 * Trang chủ người học (UC01, UC06, UC07). Hồ sơ, band, điểm yếu đọc từ PostgreSQL (synthetic_demo);
 * kế hoạch hôm nay và thẻ ôn vẫn là dữ liệu mẫu vì Agent lập kế hoạch và SRS chưa chạy.
 */
export function LearnerHome({ user, learner }: { user: SessionUser; learner: DemoLearner }) {
  const { target_band: targetBand, exam_date: examDate } = learner;
  const daysLeft = examDate ? daysBetween(planToday, examDate) : null;
  // Tên gọi: bỏ họ (chữ đầu), ví dụ "Nguyễn Minh Anh" → "Minh Anh".
  const firstName = user.name.split(" ").slice(1).join(" ") || user.name;
  const weakest = weakestDimension(learner.profile_dimensions);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title={`Chào ${firstName}`}
        subtitle={
          <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
            <TargetIcon size={16} aria-hidden="true" />
            Mục tiêu band <b className="text-navy-deep">{formatBand(targetBand)}</b>
            {examDate ? (
              <>
                · Thi ngày {formatDate(examDate)} · còn <b className="text-navy-deep">{daysLeft} ngày</b>
              </>
            ) : (
              <> · Chưa khai ngày thi, kế hoạch lập theo từng tuần</>
            )}
            {learner.hours_per_week !== null && <> · {learner.hours_per_week} giờ/tuần</>}
          </span>
        }
        aside={
          <div className="glass-card flex flex-col items-center rounded-[22px] px-6 py-3">
            <span className="text-xs font-semibold text-muted">Điểm ước lượng</span>
            <BandValue band={learner.overall_band} reason="Chưa đủ dữ liệu cả 4 kỹ năng" className="text-[34px] leading-none" />
          </div>
        }
      />
      <div className="-mt-2 px-2">
        <SyntheticSource learnerId={learner.learner_id} />
      </div>

      <section aria-label="Band từng kỹ năng" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {SKILLS.map((skill) => {
          const band = learner.bands[skill] ?? null;
          const gap = band === null || targetBand === null ? null : Math.max(0, targetBand - band);
          return (
            <Link
              key={skill}
              href={`/stats#${skill}`}
              className="glass-card flex flex-col gap-2 rounded-[22px] px-4 py-4 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
            >
              <div className="flex items-center gap-2.5">
                <SkillTile skill={skill} size={34} />
                <b>{skillLabel[skill]}</b>
              </div>
              <BandValue band={band} reason="Chưa đủ dữ liệu" className="text-[30px] leading-none" />
              <span className="text-xs text-muted">
                {gap === null ? "Chưa đủ dữ liệu" : gap === 0 ? "Đã đạt mục tiêu" : `Cách mục tiêu ${gap.toFixed(1)} band`}
              </span>
            </Link>
          );
        })}
      </section>
      <EstimateNote className="-mt-2 px-2" />

      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="flex flex-col gap-5">
          <Panel
            title="Điểm yếu lớn nhất"
            action={
              <Link href="/stats#weaknesses" className="inline-flex items-center gap-1 text-sm font-semibold text-navy hover:underline">
                Xem tất cả <ChevronRightIcon size={14} />
              </Link>
            }
          >
            <p className="mb-3 text-sm text-muted">Gộp từ lỗi ghi trong {learner.answers.length} bài làm đã lưu vào hồ sơ.</p>
            {learner.error_summary.length ? (
              <ol className="flex flex-col gap-3">
                {learner.error_summary.slice(0, 3).map((w, i) => (
                  <li key={w.code} className="glass-card flex gap-3 rounded-[20px] px-4 py-3">
                    <span className="grid size-7 shrink-0 place-items-center rounded-full bg-navy text-sm font-bold text-cream">{i + 1}</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline gap-x-2">
                        <b>
                          {skillLabel[w.skill]} · {w.criterion ?? "—"} · {errorLabel(w.code)}
                        </b>
                        <span className="text-xs font-semibold text-muted">{w.count} lần</span>
                      </div>
                      {w.example && <p className="text-sm italic text-muted">“{w.example.snippet}”</p>}
                      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm font-semibold">
                        <Link href={practiceHref(w.skill)} className="text-navy hover:underline">
                          Luyện {skillLabel[w.skill]}
                        </Link>
                        {w.example && (
                          <Link href={answerHref(w.example.answer_id)} className="text-muted hover:underline">
                            Xem bài #{w.example.answer_id}
                          </Link>
                        )}
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-sm text-muted">Chưa ghi nhận lỗi nào.</p>
            )}
          </Panel>

          <Panel
            title="Việc hôm nay"
            action={
              <Link href="/stats#plan" className="inline-flex items-center gap-1 text-sm font-semibold text-navy hover:underline">
                Cả tuần <ChevronRightIcon size={14} />
              </Link>
            }
          >
            <p className="mb-3 text-xs text-muted">Kế hoạch mẫu (giả lập): Agent lập kế hoạch chưa đọc hồ sơ này.</p>
            <TodayPlan days={weekPlan} />
          </Panel>
        </div>

        <div className="flex flex-col gap-5">
          <Panel title="Kiểm tra đầu vào">
            {learner.placement_at ? (
              <div className="flex flex-col gap-3">
                <p className="text-sm text-muted">
                  Làm ngày {formatDate(learner.placement_at)}.
                  {weakest && (
                    <>
                      {" "}
                      Tiêu chí Writing yếu nhất: <b className="text-navy-deep">{weakest}</b>
                    </>
                  )}
                </p>
                <div className="grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                  {SKILLS.map((skill) => (
                    <div key={skill} className="glass-card rounded-[16px] py-2">
                      <div className="text-xs text-muted">{skillLabel[skill]}</div>
                      <BandValue band={learner.bands[skill] ?? null} className="text-lg" />
                    </div>
                  ))}
                </div>
                <PillLink href="/placement" tone="glass">
                  Kiểm tra lại
                </PillLink>
              </div>
            ) : (
              <div className="flex flex-col items-start gap-3">
                <p className="text-sm text-muted">Làm bài rút gọn 4 kỹ năng để có band đầu vào và kế hoạch học đầu tiên.</p>
                <PillLink href="/placement" tone="orange">
                  Bắt đầu kiểm tra
                </PillLink>
              </div>
            )}
          </Panel>

          <Panel title="Ôn thẻ hôm nay" id="srs">
            <p className="mb-3 text-xs text-muted">Thẻ mẫu (giả lập).</p>
            <ReviewCards cards={reviewCards} due={srsDueToday} />
          </Panel>

          <Panel title="Luyện nhanh">
            <div className="grid grid-cols-2 gap-2">
              {SKILLS.map((skill) => (
                <QuickLink key={skill} skill={skill} href="/exercises" label={skillLabel[skill]} />
              ))}
            </div>
            <div className="mt-3">
              <PillLink href="/mock">Vào Thi thử</PillLink>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}

function QuickLink({ skill, href, label }: { skill: Skill; href: string; label: string }) {
  return (
    <Link
      href={href}
      className="glass-card flex items-center gap-2 rounded-[16px] px-3 py-2.5 text-sm font-semibold hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
    >
      <SkillTile skill={skill} size={28} />
      {label}
    </Link>
  );
}
