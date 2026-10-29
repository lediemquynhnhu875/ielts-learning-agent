"use client";

import { useMemo, useState } from "react";
import { createExercise } from "@/lib/api/client";
import { learnerCards, type ExerciseCard as Card } from "@/mock-data/exercises";
import { EmptyList, Rise } from "./admin-exercise-bank";
import { BankHeader } from "./bank-header";
import { runCreateJob, type CreateRequest } from "./create-job";
import { CreateExerciseForm } from "./create-exercise-form";
import { ExerciseCard } from "./exercise-card";
import { GeneratingCard, type CreateJob } from "./generating-card";
import { SkillTabs } from "./skill-tabs";
import { useCardFilter } from "./use-card-filter";

const verifiedCards = learnerCards("all");

/**
 * Trang Kho đề của người học (màn 11 trong mock).
 * Chỉ hiện bài `verified`; không có trạng thái, đáp án hay trace.
 * "Tạo bài" gọi POST /api/exercises thật; danh sách có sẵn vẫn là mock vì backend chưa có endpoint liệt kê bài.
 */
export function LearnerExerciseBank({ canCreate }: { canCreate: boolean }) {
  const [created, setCreated] = useState<Card[]>([]);
  const source = useMemo(() => [...created, ...verifiedCards], [created]);
  const { skill, setSkill, query, setQuery, cards } = useCardFilter(source);
  const [job, setJob] = useState<CreateJob | null>(null);

  async function create(request: CreateRequest) {
    const base = { id: `job-${Date.now()}`, request, startedAt: Date.now() };
    setJob({ ...base, state: "running" });
    const result = await runCreateJob(request, (body) => createExercise(body));
    if (result.ok) {
      setCreated((list) => [result.card, ...list]);
      setJob(null);
    } else {
      setJob({ ...base, state: "failed", message: result.message, traceId: result.traceId });
    }
  }

  const showJob = canCreate && job && (skill === "all" || job.request.skill === skill);

  return (
    <div className="flex flex-col gap-4">
      <BankHeader query={query} onQueryChange={setQuery} />
      <div
        className={`grid grid-cols-1 items-start gap-5 ${canCreate ? "min-[1150px]:grid-cols-[minmax(0,1fr)_280px]" : ""}`}
      >
        <div className="flex min-w-0 flex-col gap-4">
          <SkillTabs value={skill} onChange={setSkill} />
          <section key={skill} aria-label="Danh sách bài" className="flex flex-col gap-3.5">
            {showJob && (
              <GeneratingCard key={job.id} job={job} onRetry={() => create(job.request)} onDismiss={() => setJob(null)} />
            )}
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
            <CreateExerciseForm onCreate={create} busy={job?.state === "running"} />
          </aside>
        )}
      </div>
    </div>
  );
}
