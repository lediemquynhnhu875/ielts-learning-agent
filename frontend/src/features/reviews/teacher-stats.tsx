import Link from "next/link";
import { PageHeader, Panel, RatioBar } from "@/components/ui";

/** Thanh số đếm (không in %): độ dài so với nhóm lớn nhất, số thật in bên phải. */
function CountBar({
  value,
  max,
  label,
}: {
  value: number;
  max: number;
  label: string;
}) {
  return (
    <div
      role="img"
      aria-label={label}
      className="h-2 overflow-hidden rounded-full bg-navy/10"
    >
      <div
        className="h-full rounded-full bg-navy"
        style={{ width: `${(value / max) * 100}%` }}
      />
    </div>
  );
}
import { REJECTION_LABELS } from "@/features/demo/labels";
import { SyntheticSource } from "@/features/demo/states";
import type { DemoStats } from "@/lib/api/demo";
import { formatBand } from "@/lib/format";

const percent = (value: number) => `${Math.round(value * 100)}%`;
const thousands = (value: number) => value.toLocaleString("vi-VN");

/**
 * Thống kê của giáo viên trên toàn bộ dữ liệu sinh (synthetic_demo): học viên, bài làm, tỉ lệ lệch band
 * theo tiêu chí và pipeline sinh dữ liệu. Band kịch bản và band model đều là ước lượng, không phải điểm chuẩn
 * (quy định 1.5.3), nên tỉ lệ lệch chỉ dùng để hiệu chỉnh, không phải độ chính xác chấm.
 */
export function TeacherStats({ stats }: { stats: DemoStats }) {
  const { learners, answers, disagreement, generation } = stats;
  const maxBand = Math.max(
    ...learners.by_overall_band.map((b) => b.learners),
    1,
  );
  const maxAttempts = Math.max(
    ...generation.attempts_per_job.map((a) => a.jobs),
    1,
  );
  const rejected = generation.rejections.reduce((sum, r) => sum + r.count, 0);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Thống kê"
        subtitle="Toàn bộ dữ liệu sinh: học viên, bài làm, độ lệch band theo tiêu chí và chi phí sinh dữ liệu."
        aside={<SyntheticSource />}
      />
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile
          href="/learners"
          value={learners.total}
          label="Học viên"
          hint={`${learners.with_answers} người có bài làm`}
        />
        <Tile
          href="/answers"
          value={answers.total}
          label="Bài làm"
          hint={`${answers.writing} Writing · ${answers.speaking} Speaking`}
        />
        <Tile
          href="/reviews"
          value={answers.review}
          label="Ca chờ duyệt"
          hint="Band model lệch quá ngưỡng"
        />
        <Tile
          value={thousands(answers.errors)}
          label="Lỗi đã ghi hồ sơ"
          hint="Gồm lỗi đã cài và cờ chưa kiểm chứng"
        />
      </section>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Writing · tỉ lệ lệch từ 1 band giữa kịch bản và model">
          <p className="mb-3 text-sm text-muted">
            Trên {disagreement[0]?.cases ?? 0} bài Writing. Speaking sinh không
            có band model độc lập nên không tính.
          </p>
          <ul className="flex flex-col gap-2.5">
            {disagreement.map((d) => (
              <li key={d.criterion}>
                <div className="mb-1 flex justify-between text-sm">
                  <b>{d.criterion}</b>
                  <span className="tabular-nums text-muted">
                    {d.disputed}/{d.cases} bài
                  </span>
                </div>
                <RatioBar
                  value={d.rate}
                  label={`Writing ${d.criterion}: tỉ lệ lệch`}
                />
              </li>
            ))}
          </ul>
        </Panel>

        <Panel title="Học viên theo band tổng">
          <ul className="flex flex-col gap-1.5">
            {learners.by_overall_band.map((b) => (
              <li
                key={String(b.band)}
                className="grid grid-cols-[40px_1fr_32px] items-center gap-2 text-sm"
              >
                <b className="tabular-nums">{formatBand(b.band)}</b>
                <CountBar
                  value={b.learners}
                  max={maxBand}
                  label={`Band ${formatBand(b.band)}: ${b.learners} học viên`}
                />
                <span className="text-right tabular-nums text-muted">
                  {b.learners}
                </span>
              </li>
            ))}
          </ul>
        </Panel>

        <Panel title="Pipeline sinh bài làm">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
            <Fact
              label="Job sinh"
              value={`${generation.jobs_ok}/${generation.jobs} đạt`}
            />
            <Fact
              label="Đạt ngay lần đầu"
              value={percent(generation.first_pass_rate)}
            />
            <Fact
              label="Lượt chạy"
              value={`${generation.attempts_ok}/${generation.attempts} hợp lệ`}
            />
            <Fact
              label="Độ trễ trung bình"
              value={
                generation.avg_latency_s === null
                  ? "—"
                  : `${generation.avg_latency_s} giây`
              }
            />
            <Fact
              label="Token vào / ra"
              value={`${thousands(generation.tokens_in)} / ${thousands(generation.tokens_out)}`}
            />
            <Fact
              label="Model sinh"
              value={generation.models.join(", ") || "—"}
            />
          </dl>
          <h3 className="mb-1.5 mt-4 text-sm font-bold">
            Số lượt chạy mỗi job
          </h3>
          <ul className="flex flex-col gap-1.5">
            {generation.attempts_per_job.map((a) => (
              <li
                key={a.attempts}
                className="grid grid-cols-[64px_1fr_32px] items-center gap-2 text-sm"
              >
                <span className="tabular-nums">{a.attempts} lượt</span>
                <CountBar
                  value={a.jobs}
                  max={maxAttempts}
                  label={`${a.attempts} lượt: ${a.jobs} job`}
                />
                <span className="text-right tabular-nums text-muted">
                  {a.jobs}
                </span>
              </li>
            ))}
          </ul>
          {generation.jobs_invalid > 0 && (
            <p className="mt-2 text-xs text-muted">
              {generation.jobs_invalid} job hết số lượt mà vẫn không qua
              validator, không có bài làm.
            </p>
          )}
        </Panel>

        <Panel title="Lý do validator loại lượt sinh">
          <p className="mb-3 text-sm text-muted">
            {rejected} lý do trên các lượt bị loại; một lượt có thể có nhiều lý
            do.
          </p>
          <ul className="flex flex-col gap-2.5">
            {generation.rejections.map((r) => (
              <li key={r.reason}>
                <div className="mb-1 flex justify-between text-sm">
                  <span className="font-semibold">
                    {REJECTION_LABELS[r.reason] ?? r.reason}
                  </span>
                  <span className="tabular-nums text-muted">{r.count} lần</span>
                </div>
                <RatioBar
                  value={rejected ? r.count / rejected : 0}
                  label={`${REJECTION_LABELS[r.reason] ?? r.reason}: ${r.count}`}
                />
              </li>
            ))}
          </ul>
        </Panel>
      </div>
      <p className="px-2 text-xs text-muted">
        Band kịch bản và band model đều là ước lượng, không phải điểm chuẩn của
        giáo viên; tỉ lệ lệch dùng để hiệu chỉnh prompt, không báo cáo như độ
        chính xác chấm.
      </p>
    </div>
  );
}

function Tile({
  value,
  label,
  hint,
  href,
}: {
  value: number | string;
  label: string;
  hint: string;
  href?: string;
}) {
  const body = (
    <>
      <div className="text-[30px] font-extrabold leading-none tabular-nums">
        {value}
      </div>
      <div className="mt-1 text-sm font-semibold">{label}</div>
      <div className="text-xs text-muted">{hint}</div>
    </>
  );
  return href ? (
    <Link
      href={href}
      className="glass-card rounded-[22px] px-5 py-4 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
    >
      {body}
    </Link>
  ) : (
    <div className="glass-card rounded-[22px] px-5 py-4">{body}</div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-semibold tabular-nums">{value}</dd>
    </div>
  );
}
