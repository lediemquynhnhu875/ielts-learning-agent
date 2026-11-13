import Link from "next/link";
import { ScoreChip } from "@/components/ui";
import { formatBand, formatDate } from "@/lib/format";
import type { BandPoint } from "@/mock-data/learner";

const W = 320;
const H = 132;
const PAD = { top: 12, right: 14, bottom: 22, left: 30 };
const MIN = 4;
const MAX = 9;
const kindLabel: Record<BandPoint["kind"], string> = { placement: "Đầu vào", practice: "Luyện", mock: "Thi thử" };

const y = (band: number) => PAD.top + ((MAX - band) / (MAX - MIN)) * (H - PAD.top - PAD.bottom);

/**
 * Band một kỹ năng theo thời gian, so với mục tiêu (UC07 bước 1). Một chuỗi nên không có chú thích màu;
 * mục tiêu là vạch đứt có nhãn chữ. Mỗi điểm là liên kết tới bài làm tạo ra nó, và danh sách dưới
 * biểu đồ là bản dạng bảng (UC07: mọi band truy được về bài làm cụ thể).
 */
export function BandTrend({ points, target, label }: { points: BandPoint[]; target: number; label: string }) {
  if (points.length < 2)
    return (
      <div className="flex flex-col gap-2">
        <p className="rounded-[16px] bg-white/55 px-4 py-6 text-center text-sm text-muted">Chưa đủ dữ liệu để vẽ xu hướng</p>
        <PointList points={points} />
      </div>
    );

  const x = (i: number) => PAD.left + (i / (points.length - 1)) * (W - PAD.left - PAD.right);
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.band).toFixed(1)}`).join(" ");
  const last = points.at(-1)!;

  return (
    <div className="flex flex-col gap-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={`${label}: band theo thời gian, mục tiêu ${formatBand(target)}`}>
        {[5, 6, 7, 8].map((band) => (
          <g key={band}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(band)} y2={y(band)} className="stroke-navy/10" strokeWidth={1} />
            <text x={PAD.left - 8} y={y(band) + 4} textAnchor="end" className="fill-muted text-[10px]">
              {band}
            </text>
          </g>
        ))}
        <line x1={PAD.left} x2={W - PAD.right} y1={y(target)} y2={y(target)} className="stroke-orange" strokeWidth={2} strokeDasharray="5 4" />
        {/* Nhãn mục tiêu ở đầu trái, nhãn giá trị cuối ở đầu phải: không đè nhau khi band sát mục tiêu. */}
        <text x={PAD.left + 4} y={y(target) - 5} className="fill-muted text-[10px] font-semibold">
          Mục tiêu {formatBand(target)}
        </text>
        <path d={path} fill="none" className="stroke-navy" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {points.map((p, i) => (
          <Link key={p.date + i} href={p.href} aria-label={`${formatDate(p.date)}: band ${formatBand(p.band)}, ${p.attempt}`}>
            <title>{`${formatDate(p.date)} · Band ${formatBand(p.band)}${p.provisional ? " (tạm tính)" : ""}\n${p.attempt}`}</title>
            {/* Vùng bấm lớn hơn điểm vẽ. */}
            <circle cx={x(i)} cy={y(p.band)} r={12} className="fill-transparent" />
            <circle
              cx={x(i)}
              cy={y(p.band)}
              r={4.5}
              className={p.provisional ? "fill-white stroke-navy" : "fill-navy stroke-white"}
              strokeWidth={2}
            />
          </Link>
        ))}
        <text x={x(points.length - 1)} y={y(last.band) - 10} textAnchor="end" className="fill-navy-deep text-[11px] font-bold">
          {formatBand(last.band)}
        </text>
        <text x={PAD.left} y={H - 5} className="fill-muted text-[10px]">
          {formatDate(points[0].date).slice(0, 5)}
        </text>
        <text x={W - PAD.right} y={H - 5} textAnchor="end" className="fill-muted text-[10px]">
          {formatDate(last.date).slice(0, 5)}
        </text>
      </svg>
      <p className="text-xs text-muted">Điểm rỗng: tạm tính (gõ chữ hoặc chờ giáo viên).</p>
      <PointList points={points} />
    </div>
  );
}

function PointList({ points }: { points: BandPoint[] }) {
  if (!points.length) return null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-semibold text-navy">Các bài làm ({points.length})</summary>
      <ul className="mt-1">
        {[...points].reverse().map((p, i) => (
          <li key={p.date + i} className="flex items-center gap-2 border-t border-navy/10 py-1.5">
            <span className="w-[74px] shrink-0 text-muted tabular-nums">{formatDate(p.date)}</span>
            <Link href={p.href} className="min-w-0 flex-1 truncate hover:underline">
              {p.attempt}
            </Link>
            <span className="text-xs text-muted">{kindLabel[p.kind]}</span>
            {p.provisional && <ScoreChip kind="provisional" />}
            <b className="w-8 text-right tabular-nums">{formatBand(p.band)}</b>
          </li>
        ))}
      </ul>
    </details>
  );
}
