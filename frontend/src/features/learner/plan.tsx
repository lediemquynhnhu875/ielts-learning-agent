"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckIcon } from "@/components/icons";
import { SkillTile } from "@/components/ui";
import { formatDate, weekdayName } from "@/lib/format";
import { storageGet, storageSet } from "@/lib/storage";
import { planToday, weaknesses, type PlanDay, type PlanItem } from "@/mock-data/learner";

const KEY = "plan-done";
const weaknessArea = Object.fromEntries(weaknesses.map((w) => [w.id, w.area]));

/** Đánh dấu đã làm: lưu tạm trong trình duyệt cho tới khi có API kế hoạch (UC06). */
function useDone(items: PlanItem[]) {
  const [done, setDone] = useState<Record<string, boolean>>(() => Object.fromEntries(items.map((i) => [i.id, i.done])));
  useEffect(() => {
    try {
      const saved = JSON.parse(storageGet(KEY) ?? "{}") as Record<string, boolean>;
      // eslint-disable-next-line react-hooks/set-state-in-effect -- đọc localStorage sau khi mount để khớp HTML server
      setDone((current) => ({ ...current, ...saved }));
    } catch {
      // Dữ liệu hỏng thì dùng mặc định.
    }
  }, []);
  const toggle = (id: string) =>
    setDone((current) => {
      const next = { ...current, [id]: !current[id] };
      storageSet(KEY, JSON.stringify(next));
      return next;
    });
  return { done, toggle };
}

function PlanRow({ item, done, onToggle }: { item: PlanItem; done: boolean; onToggle: () => void }) {
  return (
    <li className="flex items-center gap-3 border-t border-navy/10 py-3 first:border-t-0">
      <button
        type="button"
        onClick={onToggle}
        aria-pressed={done}
        aria-label={done ? `Bỏ đánh dấu đã làm: ${item.title}` : `Đánh dấu đã làm: ${item.title}`}
        className={`grid size-7 shrink-0 place-items-center rounded-full border-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy ${
          done ? "border-status-correct bg-status-correct text-cream" : "border-navy/30 bg-white/70"
        }`}
      >
        {done && <CheckIcon size={14} />}
      </button>
      <SkillTile skill={item.skill} size={34} />
      <div className="min-w-0 flex-1">
        <Link href={item.href} className={`block truncate font-semibold hover:underline ${done ? "text-muted line-through" : ""}`}>
          {item.title}
        </Link>
        <span className="text-xs text-muted">
          {item.minutes} phút
          {item.weaknessId && ` · Từ điểm yếu: ${weaknessArea[item.weaknessId]}`}
        </span>
      </div>
      <span className="sr-only">{done ? "Đã làm" : "Chưa làm"}</span>
    </li>
  );
}

/** Việc hôm nay trong kế hoạch, mỗi mục ghi rõ điểm yếu nó nhắm tới. */
export function TodayPlan({ days }: { days: PlanDay[] }) {
  const today = days.find((d) => d.date === planToday);
  const items = today?.items ?? [];
  const { done, toggle } = useDone(items);
  if (!items.length) return <p className="text-sm text-muted">Hôm nay là ngày nghỉ trong kế hoạch.</p>;
  const finished = items.filter((i) => done[i.id]).length;
  return (
    <div>
      <p className="mb-1 text-sm text-muted" aria-live="polite">
        Đã làm {finished}/{items.length} việc · {items.reduce((sum, i) => sum + i.minutes, 0)} phút
      </p>
      <ul>
        {items.map((item) => (
          <PlanRow key={item.id} item={item} done={!!done[item.id]} onToggle={() => toggle(item.id)} />
        ))}
      </ul>
    </div>
  );
}

/** Kế hoạch cả tuần, gọn theo ngày. */
export function WeekPlan({ days }: { days: PlanDay[] }) {
  const all = days.flatMap((d) => d.items);
  const { done, toggle } = useDone(all);
  return (
    <ol className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {days.map((day) => {
        const isToday = day.date === planToday;
        const late = day.date < planToday && day.items.some((i) => !done[i.id]);
        return (
          <li key={day.date} className={`glass-card rounded-[20px] px-4 py-3 ${isToday ? "ring-2 ring-orange" : ""}`}>
            <div className="flex items-center justify-between gap-2">
              <b>
                {weekdayName(day.date)} · {formatDate(day.date).slice(0, 5)}
              </b>
              {isToday && <span className="rounded-full bg-orange px-2 py-0.5 text-xs font-semibold text-navy-deep">Hôm nay</span>}
              {late && <span className="rounded-full bg-status-rejected/15 px-2 py-0.5 text-xs font-semibold text-status-rejected-text">Còn việc chưa làm</span>}
            </div>
            {day.rest ? (
              <p className="py-2 text-sm text-muted">Ngày nghỉ</p>
            ) : (
              <ul>
                {day.items.map((item) => (
                  <PlanRow key={item.id} item={item} done={!!done[item.id]} onToggle={() => toggle(item.id)} />
                ))}
              </ul>
            )}
          </li>
        );
      })}
    </ol>
  );
}
