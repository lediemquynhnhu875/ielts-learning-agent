import Link from "next/link";
import { connection } from "next/server";
import { Panel } from "@/components/ui";
import { getDemoStats, type DemoStats } from "@/lib/api/demo";
import { createServerFetch } from "@/lib/backend/server-fetch";
import { formatBand } from "@/lib/format";

type SpeakingCapabilities = {
  grader_model?: string;
  grader_model_b?: string;
  question_model?: string;
  retrieval_method?: string;
  grading_ready?: boolean;
  descriptors_ready?: boolean;
  stt_ready?: boolean;
  mock_answer_mode?: string;
  configuration_error?: string | null;
  pronunciation?: { provider?: string; configured?: boolean; ielts_band_available?: boolean };
  grader_agent?: { enabled?: boolean; tools?: string[]; max_steps_per_attempt?: number; max_assessment_attempts?: number; skill?: string };
};
type WritingStatus = { models?: Record<string, string>; rubric_ready?: boolean };

/** Gọi một backend qua cùng danh sách cho phép của route trung gian; lỗi thì trả null để panel ghi "không đọc được". */
async function read<T>(path: string): Promise<T | null> {
  try {
    const response = await createServerFetch()(`/api/backend/${path}`, { method: "GET", cache: "no-store" });
    return response.ok ? ((await response.json()) as T) : null;
  } catch {
    return null;
  }
}

/**
 * Cài đặt của giáo viên: ngưỡng chuyển ca (theo mã nguồn backend), model đang chạy (đọc trực tiếp từ
 * backend Speaking 8010 và Writing 8765) và dữ liệu đang dùng. Ngưỡng và model do backend cấu hình; giao diện chỉ hiển thị.
 */
export async function TeacherSettings() {
  await connection();
  const [speaking, writing, stats] = await Promise.all([
    read<SpeakingCapabilities>("speaking/capabilities"),
    read<WritingStatus>("writing/status"),
    getDemoStats(createServerFetch()).catch((): DemoStats | null => null),
  ]);

  return (
    <div className="flex flex-col gap-5">
      <Panel title="Ngưỡng chuyển ca lên giáo viên">
        <ul className="flex flex-col gap-3 text-sm">
          <Rule title="Writing (chấm live)" source="prototypes/writing/app.py · compare_judges">
            Giám khảo A và B lệch từ <b>1.0 band</b> ở một tiêu chí thì moderator chấm lại tiêu chí đó, kèm dẫn chứng của cả hai bản.
          </Rule>
          <Rule title="Speaking" source="agents/speaking/grading.py · LangGraph teacher_review">
            A và B lệch từ <b>1.0 band</b> ở FC, LR hoặc GRA, hoặc dẫn chứng không qua kiểm tra, thì phiên ở trạng thái <code>pending_teacher</code>;
            workflow dừng ở bước giáo viên duyệt rồi mới công bố.
          </Rule>
          <Rule title="Dữ liệu sinh" source="synthetic_demo.answers · band_validation">
            Band model độc lập lệch quá <b>{formatBand(stats?.answers.review_drift_threshold ?? null)} band</b> so với band kịch bản thì vào{" "}
            <Link href="/reviews" className="font-semibold text-navy hover:underline">
              hàng đợi Duyệt điểm
            </Link>
            {stats && <> ({stats.answers.review} ca)</>}.
          </Rule>
        </ul>
      </Panel>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Speaking · cấu hình đang chạy">
          {speaking ? (
            <dl className="grid grid-cols-1 gap-y-2 text-sm sm:grid-cols-2 sm:gap-x-6">
              <Fact label="Giám khảo A" value={speaking.grader_model} />
              <Fact label="Giám khảo B" value={speaking.grader_model_b} />
              <Fact label="Model sinh câu hỏi Part 3" value={speaking.question_model} />
              <Fact label="Truy xuất band descriptors" value={speaking.retrieval_method} />
              <Fact
                label="Agent chấm"
                value={
                  speaking.grader_agent?.enabled
                    ? `${speaking.grader_agent.tools?.length ?? 0} tool, tối đa ${speaking.grader_agent.max_steps_per_attempt} bước, ${speaking.grader_agent.max_assessment_attempts} lần thử`
                    : "Tắt"
                }
              />
              <Fact label="Skill" value={speaking.grader_agent?.skill} />
              <Fact label="Thi thử" value={speaking.mock_answer_mode === "voice_only" ? "Chỉ ghi âm" : speaking.mock_answer_mode} />
              <Fact
                label="Phát âm"
                value={
                  speaking.pronunciation?.configured
                    ? `${speaking.pronunciation.provider}, ${speaking.pronunciation.ielts_band_available ? "có band" : "chỉ góp ý, chưa quy band"}`
                    : "Chưa cấu hình"
                }
              />
              <div className="col-span-full mt-1 flex flex-wrap gap-1.5">
                <Status ok={!!speaking.grading_ready} label="Chấm" />
                <Status ok={!!speaking.descriptors_ready} label="Band descriptors" />
                <Status ok={!!speaking.stt_ready} label="Nhận dạng giọng nói" />
              </div>
              {speaking.configuration_error && <p className="col-span-full text-status-rejected-text">{speaking.configuration_error}</p>}
            </dl>
          ) : (
            <Unavailable service="Speaking (cổng 8010)" />
          )}
        </Panel>

        <Panel title="Writing · cấu hình đang chạy">
          {writing ? (
            <dl className="grid grid-cols-1 gap-y-2 text-sm sm:grid-cols-2 sm:gap-x-6">
              <Fact label="Giám khảo A" value={writing.models?.A} />
              <Fact label="Giám khảo B" value={writing.models?.B} />
              <Fact label="Moderator" value={writing.models?.MODERATOR} />
              <div className="col-span-full mt-1 flex flex-wrap gap-1.5">
                <Status ok={!!writing.rubric_ready} label="Rubric Task 2" />
              </div>
            </dl>
          ) : (
            <Unavailable service="Writing (cổng 8765)" />
          )}
        </Panel>
      </div>

      <Panel title="Dữ liệu đang dùng">
        {stats ? (
          <ul className="grid gap-2 text-sm sm:grid-cols-3">
            <DataLink href="/learners" value={stats.learners.total} label="học viên giả lập" hint={`${stats.learners.with_answers} người có bài làm`} />
            <DataLink href="/answers" value={stats.answers.total} label="bài làm sinh" hint={`${stats.answers.writing} Writing · ${stats.answers.speaking} Speaking`} />
            <DataLink href="/stats" value={stats.generation.jobs} label="job sinh dữ liệu" hint={`${stats.generation.attempts} lượt chạy`} />
          </ul>
        ) : (
          <Unavailable service="API dữ liệu (cổng 8000)" />
        )}
        <p className="mt-3 text-xs text-muted">Nguồn: PostgreSQL · synthetic_demo. Band trong dữ liệu sinh là ước lượng, không phải điểm chuẩn của giáo viên.</p>
      </Panel>
    </div>
  );
}

function Rule({ title, source, children }: { title: string; source: string; children: React.ReactNode }) {
  return (
    <li className="glass-card rounded-[18px] px-4 py-3">
      <b>{title}</b>
      <p className="mt-0.5">{children}</p>
      <p className="mt-1 text-xs text-muted">Theo {source}</p>
    </li>
  );
}

function Fact({ label, value }: { label: string; value: string | number | undefined | null }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="break-words font-semibold">{value ?? "—"}</dd>
    </div>
  );
}

function Status({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${ok ? "bg-status-correct/15 text-status-correct-text" : "bg-status-rejected/15 text-status-rejected-text"}`}
    >
      {label}: {ok ? "sẵn sàng" : "chưa sẵn sàng"}
    </span>
  );
}

function Unavailable({ service }: { service: string }) {
  return <p className="text-sm text-muted">Không đọc được từ {service}. Kiểm tra backend đang chạy.</p>;
}

function DataLink({ href, value, label, hint }: { href: string; value: number; label: string; hint: string }) {
  return (
    <li>
      <Link href={href} className="glass-card flex flex-col rounded-[18px] px-4 py-3 hover:bg-white/80 focus-visible:outline-2 focus-visible:outline-navy">
        <span>
          <b className="text-2xl tabular-nums">{value}</b> {label}
        </span>
        <span className="text-xs text-muted">{hint}</span>
      </Link>
    </li>
  );
}
