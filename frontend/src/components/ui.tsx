import Link from "next/link";
import type { ReactNode } from "react";
import { skillVisual } from "@/features/exercise-bank/skill-visual";
import { formatBand } from "@/lib/format";
import { skillLabel, type Skill } from "@/mock-data/types";

/** Nhãn bắt buộc ở mọi màn có band (ui-rules mục 2). */
export const ESTIMATE_NOTE = "Điểm ước lượng do AI chấm, chỉ dùng để luyện tập, không thay thế điểm thi chính thức";

export function EstimateNote({ className = "" }: { className?: string }) {
  return <p className={`text-xs text-muted ${className}`}>{ESTIMATE_NOTE}</p>;
}

/** Tiêu đề trang dạng khối kính, kèm dòng phụ và phần bên phải (nút, số liệu). */
export function PageHeader({ title, subtitle, aside }: { title: string; subtitle?: ReactNode; aside?: ReactNode }) {
  return (
    <section className="glass relative flex flex-wrap items-center justify-between gap-5 overflow-hidden rounded-[30px] px-6 py-6 sm:px-9">
      <div
        aria-hidden="true"
        className="absolute -right-[60px] -top-20 size-[300px] rounded-full bg-[radial-gradient(circle_at_40%_40%,rgb(247_184_115/0.8),rgb(235_164_94/0.3)_60%,transparent_72%)]"
      />
      <div className="relative flex min-w-0 flex-col gap-1.5">
        <h1 className="text-[30px] font-extrabold leading-tight tracking-[-0.025em] sm:text-[36px]">{title}</h1>
        {subtitle && <div className="text-[15px] text-muted">{subtitle}</div>}
      </div>
      {aside && <div className="relative flex flex-wrap items-center gap-3">{aside}</div>}
    </section>
  );
}

/** Khối nội dung kính có tiêu đề nhỏ. */
export function Panel({
  title,
  action,
  children,
  className = "",
  id,
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <section id={id} aria-label={title} className={`glass rounded-[26px] px-4 py-4 sm:px-6 sm:py-5 ${className}`}>
      {(title || action) && (
        <div className="mb-3 flex items-center justify-between gap-3">
          {title && <h2 className="text-lg font-bold tracking-tight">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function SkillTile({ skill, size = 40 }: { skill: Skill; size?: number }) {
  const { icon: Icon, tile } = skillVisual[skill];
  return (
    <span
      aria-hidden="true"
      style={{ width: size, height: size }}
      className={`grid shrink-0 place-items-center rounded-[14px] ${tile}`}
    >
      <Icon size={Math.round(size * 0.5)} />
    </span>
  );
}

export function SkillName({ skill }: { skill: Skill }) {
  return <>{skillLabel[skill]}</>;
}

/** Ô band: số hoặc "—" kèm lý do cho trình đọc màn hình. */
export function BandValue({ band, reason, className = "" }: { band: number | null; reason?: string; className?: string }) {
  return (
    <span className={`font-extrabold tabular-nums ${className}`} title={band === null ? reason : undefined}>
      {formatBand(band)}
      {band === null && reason && <span className="sr-only"> ({reason})</span>}
    </span>
  );
}

/** Chip trạng thái điểm: "Tạm tính", "Đã qua đối chiếu", "Chờ giáo viên". Luôn có chữ, không chỉ màu. */
export function ScoreChip({ kind }: { kind: "provisional" | "reconciled" | "pending" }) {
  const style = {
    provisional: "bg-orange/34 text-status-spare-text",
    reconciled: "bg-navy/13 text-navy",
    pending: "bg-status-rejected/15 text-status-rejected-text",
  }[kind];
  const label = { provisional: "Tạm tính", reconciled: "Đã qua đối chiếu", pending: "Chờ giáo viên" }[kind];
  return <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${style}`}>{label}</span>;
}

const pill = {
  navy: "bg-navy text-cream",
  orange: "bg-orange text-navy-deep",
  glass: "bg-white/70 text-navy-deep border border-white",
};

export function PillLink({
  href,
  children,
  tone = "navy",
  external = false,
}: {
  href: string;
  children: ReactNode;
  tone?: keyof typeof pill;
  external?: boolean;
}) {
  const className = `inline-flex min-h-11 items-center gap-1.5 rounded-full px-[18px] text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy ${pill[tone]}`;
  if (external)
    return (
      <a href={href} className={className} target="_blank" rel="noreferrer">
        {children}
      </a>
    );
  return (
    <Link href={href} className={className}>
      {children}
    </Link>
  );
}

export function pillClass(tone: keyof typeof pill = "navy") {
  return `inline-flex min-h-11 items-center justify-center gap-1.5 rounded-full px-[18px] text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy disabled:cursor-not-allowed disabled:opacity-55 ${pill[tone]}`;
}

/** Thanh tỉ lệ có số đi kèm (không chỉ dùng màu). */
export function RatioBar({ value, label }: { value: number; label: string }) {
  const pct = Math.round(value * 100);
  return (
    <div className="flex items-center gap-3">
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        className="h-2 flex-1 overflow-hidden rounded-full bg-navy/10"
      >
        <div className="h-full rounded-full bg-navy" style={{ width: `${pct}%` }} />
      </div>
      <span className="w-11 text-right text-sm font-semibold tabular-nums">{pct}%</span>
    </div>
  );
}
