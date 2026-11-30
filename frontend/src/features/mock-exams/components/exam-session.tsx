"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { CheckIcon, ChevronLeftIcon, ChevronRightIcon } from "@/components/icons";
import {
  getCredentials, getMockSession, startExamSection, syncSpeaking,
  type ExamCredentials, type ExamSession, type ExamSkill,
} from "@/features/mock-exams/api";
import { linkedSpeakingId } from "@/features/mock-exams/speaking-api";
import { formatClock } from "@/features/writing/text";
import { ActiveExam } from "@/features/mock-exams/components/active-exam";
import { ExamAssistant } from "@/features/mock-exams/components/exam-assistant";
import { SpeakingRoom } from "@/features/mock-exams/components/speaking-room";
import {
  allSkills, errorMessage, firstOpenSkill, panel, primaryButton, secondaryButton, sectionLabel, skills,
} from "@/features/mock-exams/shared";

const backLink = <Link href="/mock" className={secondaryButton}><ChevronLeftIcon size={17} />Về Thi thử</Link>;

export function ExamSessionScreen({ id }: { id: string }) {
  const [session, setSession] = useState<ExamSession | null>(null);
  const [credentials, setCredentials] = useState<ExamCredentials | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const updating = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const saved = getCredentials(id);
    if (!saved) {
      queueMicrotask(() => {
        if (!controller.signal.aborted) setError("Lượt thi này chưa được lưu trên trình duyệt. Hãy mở lại từ trang Thi thử.");
      });
    } else {
      void getMockSession(saved, controller.signal).then((loaded) => {
        if (controller.signal.aborted) return;
        setCredentials(saved);
        setSession(loaded);
      }).catch((err: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(err));
      });
    }
    return () => controller.abort();
  }, [id, reload]);

  const update = useCallback(async (action: "refresh" | "sync" | ExamSkill, quiet = false) => {
    if (!credentials || updating.current) return;
    updating.current = true;
    if (!quiet) { setBusy(true); setError(""); }
    try {
      const loaded = action === "refresh" ? await getMockSession(credentials)
        : action === "sync" ? await syncSpeaking(credentials)
        : await startExamSection(credentials, action);
      setSession(loaded);
    } catch (err) {
      if (!quiet) setError(errorMessage(err));
    } finally {
      updating.current = false;
      if (!quiet) setBusy(false);
    }
  }, [credentials]);
  const syncSpeakingRoom = useCallback(() => void update("sync"), [update]);

  const nextSkill = session ? firstOpenSkill(session) : undefined;
  const nextStatus = nextSkill ? session?.sections[nextSkill].status : undefined;
  const activeWritten = nextSkill && nextSkill !== "speaking" && nextStatus === "active" ? nextSkill : undefined;
  const activeSpeaking = nextSkill === "speaking" && nextStatus === "active";
  const hasQueuedScores = !!session && allSkills.some((skill) => session.sections[skill].grading === "pending");
  useEffect(() => {
    if (activeWritten || (!activeSpeaking && !hasQueuedScores)) return;
    const action = activeSpeaking ? "sync" : "refresh";
    const onFocus = () => { if (document.visibilityState === "visible") void update(action, true); };
    const interval = window.setInterval(onFocus, 10_000);
    document.addEventListener("visibilitychange", onFocus);
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(interval);
      document.removeEventListener("visibilitychange", onFocus);
      window.removeEventListener("focus", onFocus);
    };
  }, [activeWritten, hasQueuedScores, activeSpeaking, update]);

  if (!session || !credentials) return (
    <main className={`${panel} flex flex-col items-start gap-4`}>
      {backLink}
      {error
        ? <>
            <p role="alert" className="text-sm text-status-rejected-text">{error}</p>
            <button type="button" className={primaryButton} onClick={() => { setError(""); setReload((value) => value + 1); }}>Thử lại</button>
          </>
        : <p role="status" className="text-sm text-muted">Đang mở lượt thi…</p>}
    </main>
  );

  const completed = allSkills.every((skill) => session.sections[skill].status === "submitted");
  const prior = allSkills.filter((skill) => session.sections[skill].status === "submitted").at(-1);
  return (
    <main className="flex flex-col gap-4">
      {!activeSpeaking && <header className={`${panel} flex flex-wrap items-center justify-between gap-4`}>
        <div>
          <p className="text-sm font-semibold text-muted">Nghe → Đọc → Viết → Nói</p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight sm:text-3xl">{session.title}</h1>
        </div>
        {backLink}
      </header>}
      {error && <p role="alert" className="glass-card rounded-[20px] p-4 text-sm text-status-rejected-text">{error}</p>}
      {activeSpeaking ? (
        <SpeakingRoom key={session.id} id={linkedSpeakingId(session.speaking_url)} examId={session.id} syncing={busy} onSync={syncSpeakingRoom} />
      ) : activeWritten ? (
        <ActiveExam key={`${session.id}:${activeWritten}`} credentials={credentials} session={session} skill={activeWritten} onSession={setSession} />
      ) : nextSkill ? (
        <section className={`${panel} flex flex-col items-start gap-4`}>
          {prior && session.sections[nextSkill].status !== "paused" && <p className="inline-flex items-center gap-2 rounded-full bg-white/75 px-3 py-1.5 text-sm font-semibold text-status-correct-text">
            <CheckIcon size={16} />Đã nộp {skills[prior].name}
          </p>}
          <div className="flex items-center gap-3">
            <span className="grid size-12 place-items-center rounded-2xl bg-navy text-cream"><SkillIcon skill={nextSkill} /></span>
            <div>
              <h2 className="text-xl font-extrabold">{skills[nextSkill].name}</h2>
              <p className="mt-1 text-sm text-muted">{skills[nextSkill].description}</p>
            </div>
          </div>
          {nextSkill === "speaking"
            ? <p className="text-sm text-muted">Chuẩn bị micro để bắt đầu phần Nói.</p>
            : session.sections[nextSkill].status === "paused"
            ? <p className="text-sm text-muted">Đã tạm dừng · Còn {formatClock(session.sections[nextSkill].remaining_seconds)}</p>
            : <p className="text-sm text-muted">Đồng hồ chạy khi bạn bấm bắt đầu.</p>}
          <button type="button" className={primaryButton} disabled={busy} onClick={() => void update(nextSkill)}>
            {busy ? "Đang mở…" : `${session.sections[nextSkill].status === "paused" ? "Tiếp tục" : "Bắt đầu"} ${skills[nextSkill].name}`}
            <ChevronRightIcon size={17} />
          </button>
        </section>
      ) : completed ? (
        <section className={`${panel} flex flex-col items-start gap-3`}>
          <h2 className="flex items-center gap-2 text-xl font-extrabold"><CheckIcon size={19} className="text-status-correct-text" /> Đã nộp đủ 4 kỹ năng</h2>
        </section>
      ) : <p className={`${panel} text-sm text-muted`}>Bộ đề chưa có đủ nội dung cho phiên thi.</p>}
      {completed && (
        <ExamResults session={session} onRefresh={() => void update("refresh")} busy={busy} />
      )}
      <ExamAssistant credentials={credentials} />
    </main>
  );
}

function SkillIcon({ skill }: { skill: ExamSkill }) {
  const Icon = skills[skill].Icon;
  return <Icon size={22} />;
}

function ExamResults({ session, busy, onRefresh }: { session: ExamSession; busy: boolean; onRefresh: () => void }) {
  const queued = allSkills.some((skill) => session.sections[skill].grading === "pending");
  return (
    <section className={panel} aria-label="Kết quả thi thử">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold">Kết quả</h2>
        {typeof session.overall_band === "number"
          ? <p className="rounded-full bg-navy px-4 py-2 text-sm font-semibold text-cream">Overall {session.overall_band.toFixed(1)}</p>
          : <p className="text-sm text-muted">Overall có khi đủ điểm cả 4 kỹ năng.</p>}
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-2 lg:grid-cols-4">
        {allSkills.map((skill) => {
          const { result } = session.sections[skill];
          return <div key={skill} className="glass-card rounded-[18px] p-3">
            <dt className="text-sm font-semibold">{skills[skill].label}</dt>
            <dd className="mt-1 text-sm text-muted">
              {typeof result?.band === "number" ? `Band ${result.band.toFixed(1)}` : sectionLabel(session, skill)}
              {result?.total_questions ? ` · ${result.raw_score}/${result.total_questions}` : ""}
            </dd>
          </div>;
        })}
      </dl>
      {queued && <button type="button" disabled={busy} className={`${secondaryButton} mt-4`} onClick={onRefresh}>Cập nhật điểm</button>}
    </section>
  );
}
