import { SparkleIcon } from "@/components/icons";
import type { GeneratingExercise } from "@/mock-data/reading-listening";
import { skillLabel } from "@/mock-data/types";

const STEPS = 5;

/** Card bài người học đang tạo: viền cam, nền sọc, tiến trình 5 chặng kiểm chứng. */
export function GeneratingCard({ item }: { item: GeneratingExercise }) {
  return (
    <div
      aria-live="polite"
      className="glass-card grid min-h-[118px] grid-cols-[64px_minmax(0,1fr)] items-center gap-x-4 gap-y-3 rounded-[26px] bg-[#fff4e2]/90 py-3.5 pl-3.5 pr-5 shadow-[0_0_0_2px_#eba45e,0_12px_30px_rgb(235_164_94/0.3)] sm:grid-cols-[88px_minmax(0,1fr)_auto] sm:gap-5 sm:pr-6"
    >
      <span className="grid size-16 place-items-center self-start rounded-[18px] bg-[repeating-linear-gradient(115deg,rgb(235_164_94/0.22)_0_14px,rgb(235_164_94/0.38)_14px_28px)] text-navy sm:size-[88px] sm:self-center sm:rounded-[20px]">
        <SparkleIcon size={34} strokeWidth={1.8} className="size-7 sm:size-9" />
      </span>

      <div className="min-w-0">
        <b className="block truncate text-base font-bold leading-[1.3] sm:text-[17px]">{item.topic}</b>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Chip>{skillLabel[item.skill]}</Chip>
          <Chip>Band {item.targetBand.toFixed(1)}</Chip>
          <Chip>{item.questionCount} câu</Chip>
        </div>
        <div className="mt-2.5 flex flex-wrap items-center gap-2.5">
          <span
            className="flex gap-[5px]"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={STEPS}
            aria-valuenow={item.step}
            aria-label="Tiến trình tạo bài"
          >
            {Array.from({ length: STEPS }, (_, i) => (
              <i key={i} className={`block h-[7px] w-7 rounded ${i < item.step ? "bg-navy" : "bg-navy/18"}`} />
            ))}
          </span>
          <span className="text-[13px] font-semibold text-[#8a5a1e]">
            Đang tạo, bước {item.step}/{STEPS}
          </span>
        </div>
      </div>

      <span className="col-span-2 justify-self-end rounded-full border border-navy/25 bg-white/70 px-[18px] py-2.5 text-sm font-semibold text-muted sm:col-span-1">
        Chờ kiểm chứng
      </span>
    </div>
  );
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-full border border-navy/12 bg-white/75 px-2.5 py-[3px] text-xs font-semibold text-navy-deep">
      {children}
    </span>
  );
}
