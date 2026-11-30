import { WithSession } from "@/components/with-session";
import Link from "next/link";
import { Suspense } from "react";
import { ChevronRightIcon } from "@/components/icons";
import { LearnerOnly } from "@/components/learner-only";
import { BandValue, EstimateNote, PageHeader, Panel, PillLink, SkillTile } from "@/components/ui";
import { weakestDimension } from "@/features/demo/labels";
import { loadDemoLearner } from "@/features/demo/load";
import { DemoDataError, SyntheticSource } from "@/features/demo/states";
import { formatDate } from "@/lib/format";
import { placementSections } from "@/mock-data/learner";

/**
 * Kiểm tra đầu vào 4 kỹ năng (UC01): giới thiệu cấu trúc và thời gian từng phần, rồi vào từng phần.
 * Bài rút gọn chưa có luồng riêng ở backend: mỗi phần mở màn làm bài sẵn có của kỹ năng đó.
 */
export default function Page() {
  return <WithSession>{(user) => (user?.role !== "learner" ? <LearnerOnly /> : <PageBody />)}</WithSession>;
}

function PageBody() {
  const total = placementSections.reduce((sum, s) => sum + s.minutes, 0);
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Kiểm tra đầu vào"
        subtitle={`Bài rút gọn 4 kỹ năng, khoảng ${total} phút. Thoát giữa chừng vẫn lưu tiến độ; phần đã xong vẫn được chấm.`}
      />

      <Suspense fallback={null}>
        <LastResult />
      </Suspense>

      <Panel title="Các phần">
        <ol className="flex flex-col gap-2">
          {placementSections.map((s, i) => (
            <li key={s.skill}>
              <Link
                href={s.href}
                className="glass-card flex items-center gap-4 rounded-[20px] px-4 py-3 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy"
              >
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-navy text-sm font-bold text-cream">{i + 1}</span>
                <SkillTile skill={s.skill} size={36} />
                <div className="min-w-0 flex-1">
                  <b>{s.title}</b>
                  <p className="text-sm text-muted">{s.detail}</p>
                </div>
                <span className="whitespace-nowrap text-sm font-semibold tabular-nums">{s.minutes} phút</span>
                <ChevronRightIcon size={16} />
              </Link>
            </li>
          ))}
        </ol>
        <p className="mt-3 text-sm text-muted">
          Listening và Reading chấm bằng code; Writing và Speaking do hai giám khảo AI chấm độc lập. Không câu hỏi nào lấy từ đề thi có bản quyền.
        </p>
        <div className="mt-3">
          <PillLink href={placementSections[0].href} tone="orange">
            Bắt đầu từ Listening
          </PillLink>
        </div>
      </Panel>
    </div>
  );
}

/** Kết quả lần trước: cùng hồ sơ PostgreSQL với trang chủ (ngày làm, band từng kỹ năng, tiêu chí yếu nhất). */
async function LastResult() {
  const result = await loadDemoLearner();
  if ("error" in result) return <DemoDataError message={result.error} status={result.status} />;
  const learner = result.data;
  if (!learner.placement_at) return null;
  const weakest = weakestDimension(learner.profile_dimensions);
  return (
    <Panel title={`Kết quả lần trước · ${formatDate(learner.placement_at)}`}>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {placementSections.map((s) => (
          <div key={s.skill} className="glass-card flex items-center gap-3 rounded-[18px] px-4 py-3">
            <SkillTile skill={s.skill} size={32} />
            <span className="flex-1 font-semibold">{s.title}</span>
            <BandValue band={learner.bands[s.skill] ?? null} className="text-xl" />
          </div>
        ))}
      </div>
      {weakest && (
        <p className="mt-3 text-sm text-muted">
          Tiêu chí Writing yếu nhất: <b className="text-navy-deep">{weakest}</b>. Kế hoạch học đầu tiên được lập từ kết quả này.
        </p>
      )}
      <div className="mt-1 flex flex-col gap-0.5">
        <EstimateNote />
        <SyntheticSource learnerId={learner.learner_id} />
      </div>
    </Panel>
  );
}
