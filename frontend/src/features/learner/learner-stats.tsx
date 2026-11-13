import Link from "next/link";
import { BandValue, EstimateNote, PageHeader, Panel, RatioBar, ScoreChip, SkillTile } from "@/components/ui";
import { formatBand } from "@/lib/format";
import {
  bandHistory,
  criterionScores,
  currentBands,
  mockProfile,
  questionTypeAccuracy,
  weaknesses,
  weekPlan,
  type CriterionScore,
} from "@/mock-data/learner";
import { skillLabel, type Skill } from "@/mock-data/types";
import { BandTrend } from "./band-trend";
import { WeekPlan } from "./plan";

const SKILLS: Skill[] = ["listening", "reading", "writing", "speaking"];

/** Tiến độ và báo cáo band của người học (UC07); kế hoạch tuần (UC06). Chỉ đọc. */
export function LearnerStats() {
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Tiến độ"
        subtitle={<>Band ước lượng theo thời gian so với mục tiêu {formatBand(mockProfile.targetBand)}. Bấm một điểm để mở bài làm.</>}
        aside={
          <div className="glass-card flex flex-col items-center rounded-[22px] px-6 py-3">
            <span className="text-xs font-semibold text-muted">Điểm ước lượng</span>
            <BandValue band={currentBands.overall} className="text-[34px] leading-none" />
          </div>
        }
      />
      <EstimateNote className="-mt-2 px-2" />

      <section aria-label="Band theo kỹ năng" className="grid gap-4 md:grid-cols-2">
        {SKILLS.map((skill) => (
          <Panel key={skill} id={skill}>
            <div className="mb-2 flex items-center gap-2.5">
              <SkillTile skill={skill} size={32} />
              <h2 className="flex-1 text-lg font-bold">{skillLabel[skill]}</h2>
              <BandValue band={currentBands.skills[skill]} reason="Chưa đủ dữ liệu" className="text-2xl" />
            </div>
            <BandTrend points={bandHistory[skill]} target={mockProfile.targetBand} label={skillLabel[skill]} />
          </Panel>
        ))}
      </section>

      <section aria-label="Chi tiết" className="grid gap-4 xl:grid-cols-2">
        <Panel title="Writing · tiêu chí lần chấm gần nhất">
          <CriteriaTable rows={criterionScores.writing} />
        </Panel>
        <Panel title="Speaking · tiêu chí lần chấm gần nhất">
          <CriteriaTable rows={criterionScores.speaking} />
        </Panel>
        <Panel title="Reading · tỉ lệ đúng theo dạng câu">
          <Accuracy rows={questionTypeAccuracy.reading} skill="Reading" />
        </Panel>
        <Panel title="Listening · tỉ lệ đúng theo dạng câu">
          <Accuracy rows={questionTypeAccuracy.listening} skill="Listening" />
        </Panel>
      </section>

      <Panel title="Điểm yếu đang theo dõi" id="weaknesses">
        <p className="mb-3 text-sm text-muted">Ghi theo 3 tầng: kỹ năng → tiêu chí hoặc dạng câu → lỗi cụ thể. Số lần tính trong 14 ngày gần nhất.</p>
        <ol className="grid gap-3 md:grid-cols-2">
          {weaknesses.map((w) => (
            <li key={w.id} className="glass-card flex flex-col gap-1 rounded-[20px] px-4 py-3">
              <div className="flex items-center gap-2">
                <SkillTile skill={w.skill} size={28} />
                <b className="flex-1">
                  {skillLabel[w.skill]} → {w.area}
                </b>
                <span className="text-xs font-semibold text-muted">{w.count} lần</span>
              </div>
              <p className="text-sm">{w.detail}</p>
              <div className="flex flex-wrap gap-x-4 text-sm font-semibold">
                <Link href={w.practice.href} className="text-navy hover:underline">
                  {w.practice.label}
                </Link>
                <Link href={w.example.href} className="text-muted hover:underline">
                  Bài minh họa: {w.example.label}
                </Link>
              </div>
            </li>
          ))}
        </ol>
      </Panel>

      <Panel title="Kế hoạch tuần này" id="plan">
        <p className="mb-3 text-sm text-muted">
          Mỗi việc nhắm vào một điểm yếu đã ghi nhận. Đổi thời lượng học hoặc ngày nghỉ ở <Link href="/settings" className="font-semibold text-navy hover:underline">Cài đặt</Link>.
        </p>
        <WeekPlan days={weekPlan} />
      </Panel>
    </div>
  );
}

function CriteriaTable({ rows }: { rows: CriterionScore[] }) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-muted">
          <th className="py-1 font-semibold">Tiêu chí</th>
          <th className="w-12 py-1 text-right font-semibold">A</th>
          <th className="w-12 py-1 text-right font-semibold">B</th>
          <th className="w-16 py-1 text-right font-semibold">Điểm</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.code} className="border-t border-navy/10">
            <td className="py-2">
              <span className="font-semibold">{row.name}</span>
              <div className="mt-0.5 flex flex-wrap gap-1">
                {row.state && <ScoreChip kind={row.state} />}
                {row.note && <span className="text-xs text-muted">{row.note}</span>}
              </div>
            </td>
            <td className="py-2 text-right tabular-nums">{formatBand(row.a)}</td>
            <td className="py-2 text-right tabular-nums">{formatBand(row.b)}</td>
            <td className="py-2 text-right">
              <BandValue band={row.band} reason={row.state === "pending" ? "Chờ giáo viên" : row.note} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Accuracy({ rows, skill }: { rows: { type: string; correct: number; total: number }[]; skill: string }) {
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
            <RatioBar value={row.correct / row.total} label={`${skill} ${row.type}: tỉ lệ đúng`} />
          </li>
        ))}
    </ul>
  );
}
