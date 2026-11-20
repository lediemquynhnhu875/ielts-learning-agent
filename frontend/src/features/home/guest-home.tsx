import { PageHeader, Panel, PillLink, SkillTile } from "@/components/ui";
import type { Skill } from "@/mock-data/types";

const features: { skill: Skill; title: string; line: string }[] = [
  { skill: "reading", title: "Reading", line: "Bài đọc nguyên bản do agent sinh, đáp án đã được một agent khác tự giải lại để kiểm chứng." },
  { skill: "listening", title: "Listening", line: "Kịch bản đã kiểm chứng, đọc bằng nhiều giọng và accent." },
  { skill: "writing", title: "Writing", line: "Hai giám khảo AI chấm độc lập theo band descriptors, mỗi điểm kèm câu trích từ bài." },
  { skill: "speaking", title: "Speaking", line: "Thi thử đủ 3 phần, Part 3 hỏi đào sâu từ chính câu trả lời của bạn." },
];

/** Trang chủ khi chưa đăng nhập. */
export function GuestHome() {
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Luyện IELTS Academic cùng agent"
        subtitle="Kiểm tra đầu vào, luyện 4 kỹ năng, nhận kế hoạch học theo điểm yếu của chính bạn."
        aside={
          <>
            <PillLink href="/register" tone="orange">
              Đăng ký
            </PillLink>
            <PillLink href="/login" tone="glass">
              Đăng nhập
            </PillLink>
          </>
        }
      />
      <section className="grid gap-3 sm:grid-cols-2">
        {features.map((f) => (
          <Panel key={f.skill}>
            <div className="flex items-start gap-3">
              <SkillTile skill={f.skill} size={44} />
              <div>
                <h2 className="text-lg font-bold">{f.title}</h2>
                <p className="text-sm text-muted">{f.line}</p>
              </div>
            </div>
          </Panel>
        ))}
      </section>
      <p className="px-2 text-xs text-muted">
        Mọi band là điểm ước lượng do AI chấm, chỉ dùng để luyện tập, không thay thế điểm thi chính thức.
      </p>
    </div>
  );
}
