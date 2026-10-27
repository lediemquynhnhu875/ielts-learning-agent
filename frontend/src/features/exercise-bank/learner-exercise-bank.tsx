"use client";

import { useState } from "react";
import { learnerCards } from "@/mock-data/exercises";
import { generatingExercise, type GeneratingExercise } from "@/mock-data/reading-listening";
import { EmptyList, Rise } from "./admin-exercise-bank";
import { BankHeader } from "./bank-header";
import { CreateExerciseForm, type CreateRequest } from "./create-exercise-form";
import { ExerciseCard } from "./exercise-card";
import { GeneratingCard } from "./generating-card";
import { SkillTabs } from "./skill-tabs";
import { useCardFilter } from "./use-card-filter";

const verifiedCards = learnerCards("all");

/**
 * Trang Kho đề của người học (màn 11 trong mock).
 * Chỉ hiện bài `verified`; không có trạng thái, đáp án hay trace.
 * Chưa nối POST /api/exercises: bấm "Tạo bài" chỉ thêm một card đang tạo giả lập.
 */
export function LearnerExerciseBank({ canCreate }: { canCreate: boolean }) {
  const { skill, setSkill, query, setQuery, cards } = useCardFilter(verifiedCards);
  const [generating, setGenerating] = useState<GeneratingExercise[]>([generatingExercise]);

  function create(request: CreateRequest) {
    setGenerating((list) => [
      { id: `gen-${Date.now()}`, skill: request.skill, topic: request.topic, targetBand: request.targetBand, questionCount: request.questionCount, step: 1 },
      ...list,
    ]);
  }

  const visibleGenerating = generating.filter((g) => skill === "all" || g.skill === skill);

  return (
    <div className="flex flex-col gap-4">
      <BankHeader query={query} onQueryChange={setQuery} />
      <div
        className={`grid grid-cols-1 items-start gap-5 ${canCreate ? "min-[1150px]:grid-cols-[minmax(0,1fr)_280px]" : ""}`}
      >
        <div className="flex min-w-0 flex-col gap-4">
          <SkillTabs value={skill} onChange={setSkill} />
          <section key={skill} aria-label="Danh sách bài" className="flex flex-col gap-3.5">
            {canCreate && visibleGenerating.map((item) => <GeneratingCard key={item.id} item={item} />)}
            {cards.length > 0 ? (
              cards.map((card, i) => (
                <Rise key={card.id} index={i}>
                  <ExerciseCard card={card} variant="learner" />
                </Rise>
              ))
            ) : (
              <EmptyList />
            )}
          </section>
        </div>
        {canCreate && (
          <aside aria-label="Tạo bài mới">
            <CreateExerciseForm onCreate={create} />
          </aside>
        )}
      </div>
    </div>
  );
}
