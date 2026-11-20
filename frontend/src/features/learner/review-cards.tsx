"use client";

import { useState } from "react";
import { pillClass } from "@/components/ui";
import type { ReviewCard } from "@/mock-data/learner";

type Grade = "again" | "hard" | "good";
const gradeLabel: Record<Grade, string> = { again: "Chưa nhớ", hard: "Nhớ mang máng", good: "Nhớ rồi" };

/**
 * Ôn thẻ lặp lại (UC06 bước 2). Bấm mức nhớ thì sang thẻ kế; lịch SM-2 thật do backend tính,
 * ở đây chỉ đếm số thẻ đã ôn trong phiên.
 */
export function ReviewCards({ cards, due }: { cards: ReviewCard[]; due: number }) {
  const [index, setIndex] = useState(0);
  const [shown, setShown] = useState(false);
  const [graded, setGraded] = useState<Grade[]>([]);
  const card = cards[index];

  if (!card)
    return (
      <div className="flex flex-col items-start gap-2" aria-live="polite">
        <p className="font-semibold">Đã ôn {graded.length} thẻ trong phiên này.</p>
        <p className="text-sm text-muted">
          {graded.filter((g) => g === "again").length} thẻ &quot;Chưa nhớ&quot; sẽ quay lại sớm hơn.
        </p>
        <button type="button" className={pillClass("glass")} onClick={() => (setIndex(0), setGraded([]), setShown(false))}>
          Ôn lại từ đầu
        </button>
      </div>
    );

  const grade = (g: Grade) => {
    setGraded((list) => [...list, g]);
    setShown(false);
    setIndex((i) => i + 1);
  };

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted">
        {due} thẻ đến hạn hôm nay · thẻ {index + 1}/{cards.length} của phiên
      </p>
      <div className="glass-card rounded-[20px] px-5 py-4" aria-live="polite">
        <p className="text-[17px] font-semibold leading-snug">{card.front}</p>
        {shown && <p className="mt-2 text-[17px] font-bold text-status-correct-text">{card.back}</p>}
        <p className="mt-2 text-xs text-muted">Từ bài: {card.source}</p>
      </div>
      {shown ? (
        <div className="flex flex-wrap gap-2">
          {(Object.keys(gradeLabel) as Grade[]).map((g) => (
            <button key={g} type="button" className={pillClass(g === "good" ? "navy" : "glass")} onClick={() => grade(g)}>
              {gradeLabel[g]}
            </button>
          ))}
        </div>
      ) : (
        <button type="button" className={`${pillClass("orange")} self-start`} onClick={() => setShown(true)}>
          Xem đáp án
        </button>
      )}
    </div>
  );
}
