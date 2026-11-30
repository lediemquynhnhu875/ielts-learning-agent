"use client";

import { learnerCards } from "@/mock-data/exercises";
import { EmptyList, Rise } from "@/features/exercise-bank/components/admin-exercise-bank";
import { BackendExerciseList, useExerciseList } from "@/features/exercise-bank/components/backend-exercise-list";
import { BankHeader } from "@/features/exercise-bank/components/bank-header";
import { ExerciseCard } from "@/features/exercise-bank/components/exercise-card";
import { SkillTabs } from "@/features/exercise-bank/components/skill-tabs";
import { useCardFilter } from "@/features/exercise-bank/use-card-filter";

// Writing/Speaking: đề mẫu đã phát hành (backend chưa có API liệt kê hai kỹ năng này), như ở Kho đề.
const writingSpeakingCards = learnerCards("all").filter((card) => card.skill === "writing" || card.skill === "speaking");

/**
 * Trang Thi thử của người học, đủ 4 kỹ năng.
 * Reading/Listening: bài đã kiểm chứng từ GET /api/exercises, mở màn làm bài chế độ Thi (audio nghe một lần).
 * Writing: màn viết có hẹn giờ. Speaking: phiên chỉ ghi âm, không có Luyện gõ chữ (ui-rules #5).
 */
export function MockTestBank() {
  const { skill, setSkill, query, setQuery, cards: sampleCards } = useCardFilter(writingSpeakingCards);
  const fromBackend = skill === "all" || skill === "reading" || skill === "listening";
  const list = useExerciseList({ skill: skill === "reading" || skill === "listening" ? skill : undefined, query, enabled: fromBackend });
  const nothing = sampleCards.length === 0 && (!fromBackend || (list.state.status === "ready" && list.state.cards.length === 0));

  return (
    <div className="flex flex-col gap-4">
      <BankHeader title="Thi thử" query={query} onQueryChange={setQuery} />
      <SkillTabs value={skill} onChange={setSkill} />
      <section key={skill} aria-label="Danh sách bài" className="flex flex-col gap-3.5">
        {fromBackend && <BackendExerciseList state={list.state} onLoadMore={list.loadMore} onRetry={list.reload} variant="mock" />}
        {sampleCards.map((card, i) => (
          <Rise key={card.id} index={i}>
            <ExerciseCard card={card} variant="mock" />
          </Rise>
        ))}
        {nothing && <EmptyList />}
      </section>
    </div>
  );
}
