import Link from "next/link";
import { ChevronRightIcon, TargetIcon } from "@/components/icons";
import { BandValue, EstimateNote, PageHeader, Panel, PillLink, ScoreChip, SkillTile } from "@/components/ui";
import { TodayPlan } from "@/features/learner/plan";
import { ReviewCards } from "@/features/learner/review-cards";
import { daysBetween, formatBand, formatDate } from "@/lib/format";
import {
  bandHistory,
  currentBands,
  mockPlacement,
  mockProfile,
  planToday,
  reviewCards,
  srsDueToday,
  weaknesses,
  weekPlan,
} from "@/mock-data/learner";
import type { SessionUser } from "@/mock-data/session";
import { skillLabel, type Skill } from "@/mock-data/types";

const SKILLS: Skill[] = ["listening", "reading", "writing", "speaking"];

/** Trang chủ người học: mục tiêu, band ước lượng, việc hôm nay, điểm yếu, ôn thẻ (UC01, UC06, UC07). */
export function LearnerHome({ user }: { user: SessionUser }) {
  const { targetBand, examDate } = mockProfile;
  const daysLeft = examDate ? daysBetween(planToday, examDate) : null;
  // Tên gọi: bỏ họ (chữ đầu), ví dụ "Nguyễn Minh Anh" → "Minh Anh".
  const firstName = user.name.split(" ").slice(1).join(" ") || user.name;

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
          </span>
        }
        aside={
          <div className="glass-card flex flex-col items-center rounded-[22px] px-6 py-3">
            <span className="text-xs font-semibold text-muted">Điểm ước lượng</span>
            <BandValue band={currentBands.overall} reason="Chưa đủ dữ liệu cả 4 kỹ năng" className="text-[34px] leading-none" />
          </div>
        }
      />

      <section aria-label="Band từng kỹ năng" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {SKILLS.map((skill) => {
          const band = currentBands.skills[skill];
          const last = bandHistory[skill].at(-1);
          const gap = band === null ? null : Math.max(0, targetBand - band);
          return (
            <Link
              key={skill}
              href={`/stats#${skill}`}
              className="glass-card flex flex-col gap-2 rounded-[22px] px-4 py-4 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
            >
              <div className="flex items-center gap-2.5">
                <SkillTile skill={skill} size={34} />
                <b>{skillLabel[skill]}</b>
                {last?.provisional && <ScoreChip kind="provisional" />}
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
            title="Việc hôm nay"
            action={
              <Link href="/stats#plan" className="inline-flex items-center gap-1 text-sm font-semibold text-navy hover:underline">
                Cả tuần <ChevronRightIcon size={14} />
              </Link>
            }
          >
            <TodayPlan days={weekPlan} />
          </Panel>

          <Panel
            title="Điểm yếu lớn nhất"
            action={
              <Link href="/stats#weaknesses" className="inline-flex items-center gap-1 text-sm font-semibold text-navy hover:underline">
                Xem tất cả <ChevronRightIcon size={14} />
              </Link>
            }
          >
            <ol className="flex flex-col gap-3">
              {weaknesses.slice(0, 3).map((w, i) => (
                <li key={w.id} className="glass-card flex gap-3 rounded-[20px] px-4 py-3">
                  <span className="grid size-7 shrink-0 place-items-center rounded-full bg-navy text-sm font-bold text-cream">{i + 1}</span>
                  <div className="min-w-0 flex-1">
                    <b>
                      {skillLabel[w.skill]} · {w.area}
                    </b>
                    <p className="text-sm text-muted">{w.detail}</p>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm font-semibold">
                      <Link href={w.practice.href} className="text-navy hover:underline">
                        {w.practice.label}
                      </Link>
                      <Link href={w.example.href} className="text-muted hover:underline">
                        Xem bài: {w.example.label}
                      </Link>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          </Panel>
        </div>

        <div className="flex flex-col gap-5">
          <Panel title="Ôn thẻ hôm nay" id="srs">
            <ReviewCards cards={reviewCards} due={srsDueToday} />
          </Panel>

          <Panel title="Kiểm tra đầu vào">
            {mockPlacement.status === "done" ? (
              <div className="flex flex-col gap-3">
                <p className="text-sm text-muted">
                  Làm ngày {formatDate(mockPlacement.takenAt!)}. Tiêu chí yếu nhất: <b className="text-navy-deep">{mockPlacement.weakestCriterion}</b>
                </p>
                <div className="grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                  {SKILLS.map((skill) => (
                    <div key={skill} className="glass-card rounded-[16px] py-2">
                      <div className="text-xs text-muted">{skillLabel[skill]}</div>
                      <BandValue band={mockPlacement.bands[skill]} className="text-lg" />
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

          <Panel title="Luyện nhanh">
            <div className="grid grid-cols-2 gap-2">
              <QuickLink skill="reading" href="/exercises" label="Reading" />
              <QuickLink skill="listening" href="/exercises" label="Listening" />
              <QuickLink skill="writing" href="/exercises" label="Writing" />
              <QuickLink skill="speaking" href="/exercises" label="Speaking" />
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
