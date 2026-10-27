"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { CheckIcon, ChevronDownIcon, ChevronLeftIcon } from "@/components/icons";
import { StatusChip, StatusMark } from "@/features/exercise-bank/status-chip";
import { skillVisual } from "@/features/exercise-bank/skill-visual";
import { statusLabel, type ExerciseStatus, type Skill } from "@/mock-data/types";

type DetailHeaderProps = {
  skill: Skill;
  title: string;
  status: ExerciseStatus;
  /** Band, số câu / Task / Part: hiển thị sau chip trạng thái. */
  meta: ReactNode;
};

/**
 * Header trang chi tiết (quản trị): quay lại, ô kỹ năng, tên bài, trạng thái, nút "Đổi trạng thái".
 * Backend chưa có endpoint đổi trạng thái: menu chỉ đổi trạng thái tại chỗ (giả lập).
 */
export function DetailHeader({ skill, title, status: initialStatus, meta }: DetailHeaderProps) {
  const [status, setStatus] = useState(initialStatus);
  const { icon: Icon, tile } = skillVisual[skill];

  return (
    <header className="flex flex-wrap items-center gap-x-4 gap-y-3">
      <Link
        href="/exercises"
        aria-label="Quay lại Kho đề"
        className="glass grid size-10 shrink-0 place-items-center rounded-full hover:bg-white/70"
      >
        <ChevronLeftIcon size={19} />
      </Link>
      <span className={`grid size-12 shrink-0 place-items-center rounded-2xl ${tile}`}>
        <Icon size={24} />
      </span>
      <div className="min-w-0 flex-1">
        <h1 className="truncate text-[26px] font-extrabold leading-tight tracking-[-0.015em]" title={title}>
          {title}
        </h1>
        <div className="mt-1.5 flex flex-wrap items-center gap-3 text-sm text-muted">
          <StatusChip status={status} />
          {meta}
        </div>
      </div>
      <StatusMenu value={status} onChange={setStatus} />
    </header>
  );
}

const order: ExerciseStatus[] = ["verified", "spare", "rejected"];

function StatusMenu({ value, onChange }: { value: ExerciseStatus; onChange: (s: ExerciseStatus) => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative ml-auto shrink-0">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-2.5 rounded-full border border-navy/25 bg-white/70 py-2.5 pl-5 pr-4 text-sm font-semibold hover:bg-white/90"
      >
        Đổi trạng thái
        <ChevronDownIcon size={16} />
      </button>
      {open && (
        <div role="menu" className="glass absolute right-0 z-10 mt-2 w-48 rounded-2xl bg-white/80 p-1.5">
          {order.map((s) => (
            <button
              key={s}
              type="button"
              role="menuitemradio"
              aria-checked={value === s}
              onClick={() => {
                onChange(s);
                setOpen(false);
              }}
              className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm hover:bg-navy/8"
            >
              <StatusMark status={s} />
              <span className="flex-1">{statusLabel[s]}</span>
              {value === s && <CheckIcon size={15} className="text-navy" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
