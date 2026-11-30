"use client";

import Image from "next/image";
import { useCallback, useEffect, useRef, useState } from "react";
import { ClockIcon } from "@/components/icons";
import { QuestionList } from "@/features/practice/components/question-list";
import { groupsOf } from "@/features/practice/questions";
import { countWords, formatClock } from "@/features/writing/text";
import type { AttemptExercise } from "@/features/practice/api";
import {
  checkpointExamSection, completeAudioPart, pauseExamSection, submitExamSection,
  type ExamCredentials, type ExamProgress, type ExamSession, type WrittenSkill, type WritingTask,
} from "@/features/mock-exams/api";
import { ExamAudio } from "@/features/mock-exams/components/exam-audio";
import { errorMessage, panel, primaryButton, safeImageAddress, secondaryButton, skills } from "@/features/mock-exams/shared";

const HEARTBEAT_MS = 2_500;
const ESSAY_LIMIT = 20_000;
const blank = (value: string | undefined) => !value?.trim();
const countQuestions = (exercise: AttemptExercise) => exercise.question_groups.reduce((total, group) => total + group.questions.length, 0);

type Props = {
  credentials: ExamCredentials;
  session: ExamSession;
  skill: WrittenSkill;
  onSession: (session: ExamSession) => void;
};

export function ActiveExam({ credentials, session, skill, onSession }: Props) {
  const { id, token } = credentials;
  const section = session.sections[skill];
  const [draft, setDraft] = useState<ExamProgress>(() => ({
    answers: section.answers,
    part: section.part,
    question: section.question,
    audio_offset: section.audio_offset,
    ...(skill === "listening" ? { audio_index: section.audio_part } : {}),
  }));
  const draftRef = useRef(draft);
  const resumeQuestion = useRef(section.question);
  const dialog = useRef<HTMLDialogElement>(null);
  const live = useRef(true);
  const [remaining, setRemaining] = useState(Math.max(0, section.remaining_seconds));
  const deadline = useRef(0);
  const [busy, setBusy] = useState(false);
  const operating = useRef(false);
  const inFlight = useRef<Promise<ExamSession> | null>(null);
  const checkpointAgain = useRef(false);
  const [error, setError] = useState("");
  const [savingError, setSavingError] = useState(false);
  const contentRef = useRef<HTMLElement>(null);

  const refresh = useCallback((updated: ExamSession) => {
    if (!live.current) return;
    const saved = updated.sections[skill];
    const seconds = Math.max(0, saved.remaining_seconds);
    deadline.current = performance.now() + seconds * 1_000;
    setRemaining(seconds);
    onSession(updated);
  }, [onSession, skill]);

  const checkpoint = useCallback(async () => {
    if (operating.current || !live.current) return;
    if (inFlight.current) {
      checkpointAgain.current = true;
      return;
    }
    do {
      checkpointAgain.current = false;
      const job = checkpointExamSection({ id, token }, skill, draftRef.current);
      inFlight.current = job;
      try {
        const updated = await job;
        if (!live.current) return;
        setSavingError(false);
        refresh(updated);
        if (updated.sections[skill].status !== "active") break;
      } catch {
        if (live.current) setSavingError(true);
      } finally {
        inFlight.current = null;
      }
    } while (checkpointAgain.current && !operating.current && live.current);
  }, [id, token, skill, refresh]);

  useEffect(() => {
    live.current = true;
    const clock = window.setInterval(() => {
      if (!deadline.current) deadline.current = performance.now() + section.remaining_seconds * 1_000;
      setRemaining(Math.max(0, Math.ceil((deadline.current - performance.now()) / 1_000)));
    }, 250);
    const heartbeat = window.setInterval(() => void checkpoint(), HEARTBEAT_MS);
    return () => {
      live.current = false;
      clearInterval(clock);
      clearInterval(heartbeat);
    };
  }, [checkpoint, section.remaining_seconds]);

  useEffect(() => {
    const questionId = resumeQuestion.current;
    if (questionId && contentRef.current) {
      const row = contentRef.current.querySelector(`[data-question-id="${CSS.escape(questionId)}"]`);
      row?.scrollIntoView({ block: "nearest" });
      resumeQuestion.current = null;
    }
  }, []);

  function updateProgress(update: Partial<ExamProgress>, save: boolean) {
    draftRef.current = { ...draftRef.current, ...update };
    setDraft(draftRef.current);
    if (save) void checkpoint();
  }

  function answer(question: string, value: string) {
    updateProgress({
      answers: { ...draftRef.current.answers, [question]: value },
      question,
    }, skill !== "writing");
  }

  async function perform(action: "pause" | "submit" | "audio"): Promise<boolean> {
    if (operating.current) return false;
    operating.current = true;
    setBusy(true);
    setError("");
    try {
      if (inFlight.current) await inFlight.current.catch(() => undefined);
      const updated = action === "pause" ? await pauseExamSection(credentials, skill, draftRef.current)
        : action === "submit" ? await submitExamSection(credentials, skill, draftRef.current)
        : await completeAudioPart(credentials, draftRef.current.audio_index ?? 0);
      if (action === "audio") {
        updateProgress({
          audio_index: updated.sections.listening.audio_part,
          audio_offset: updated.sections.listening.audio_offset,
        }, false);
      }
      refresh(updated);
      return true;
    } catch (err) {
      if (live.current) setError(errorMessage(err));
      return false;
    } finally {
      operating.current = false;
      if (live.current) setBusy(false);
    }
  }

  const objectiveContent = skill === "writing" ? [] : (session.sections[skill].content ?? []);
  const writingContent = skill === "writing" ? (session.sections.writing.content ?? []) : [];
  const totalParts = skill === "writing" ? writingContent.length : objectiveContent.length;
  const currentPart = Math.min(draft.part, Math.max(0, totalParts - 1));
  const currentExercise = objectiveContent[currentPart];
  const currentTask = writingContent[currentPart];
  const questionIds = objectiveContent.flatMap((exercise) => groupsOf(exercise).flatMap((group) => group.questions.map(({ id }) => id)));
  const unanswered = questionIds.filter((id) => blank(draft.answers[id])).length;
  const blankTasks = writingContent.filter(({ id }) => blank(draft.answers[id])).length;
  const numberOffset = objectiveContent.slice(0, currentPart).reduce((total, exercise) => total + countQuestions(exercise), 0);
  const disabled = busy || remaining <= 0;
  const tabHeading = skill === "listening" ? "Part" : skill === "reading" ? "Passage" : "Task";

  return (
    <div className="space-y-4">
      <section className={panel} aria-label={skills[skill].name}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-2xl font-extrabold tracking-tight">{skills[skill].name}</h2>
          <div className="flex flex-wrap items-center gap-2">
            <div aria-label={`Thời gian còn lại ${formatClock(remaining)}`}
              className={`flex items-center gap-2 rounded-full px-4 py-2 text-lg font-bold ${remaining < 60 ? "bg-status-rejected/10 text-status-rejected-text" : "bg-white/80 text-navy"}`}>
              <ClockIcon size={20} /><time>{formatClock(remaining)}</time>
            </div>
            <button type="button" className={secondaryButton} disabled={disabled} onClick={() => void perform("pause")}>Tạm dừng</button>
          </div>
        </div>

        {error && <p role="alert" className="mt-3 text-sm text-status-rejected-text">{error}</p>}
        {savingError && <p role="status" className="mt-3 text-sm text-status-rejected-text">Chưa lưu được tiến độ. Hệ thống đang thử kết nối lại.</p>}
        {remaining <= 0 && <p role="status" className="mt-3 font-semibold text-status-rejected-text">Đã hết giờ. Hãy xác nhận nộp bài.</p>}
        {skill === "listening" && <div className="mt-4">
          <ExamAudio key={section.audio_part} credentials={credentials} part={section.audio_part}
            startOffset={section.audio_offset} disabled={disabled}
            onOffset={(audio_offset) => {
              draftRef.current = { ...draftRef.current, audio_index: section.audio_part, audio_offset };
            }}
            onComplete={() => perform("audio")}
          />
        </div>}

        <div className="mt-5 flex flex-wrap gap-2" role="group" aria-label={`${tabHeading} đang xem`}>
          {Array.from({ length: totalParts }, (_, index) => (
            <button key={index} type="button" aria-pressed={currentPart === index}
              disabled={busy}
              className={currentPart === index ? primaryButton : secondaryButton}
              onClick={() => updateProgress({ part: index, question: null }, true)}>
              {tabHeading} {index + 1}
            </button>
          ))}
        </div>
      </section>

      <section ref={contentRef} aria-label={`${tabHeading} ${currentPart + 1}`}>
        {currentExercise && <div className={skill === "reading" ? "grid items-start gap-4 xl:grid-cols-2" : ""}>
          {skill === "reading" && <article className="glass-paper rounded-[26px] px-5 py-6 sm:px-7 xl:sticky xl:top-4 xl:max-h-[78vh] xl:overflow-y-auto">
            <h3 className="text-xl font-bold">{currentExercise.title}</h3>
            <p className="mt-4 whitespace-pre-wrap text-[15px] leading-relaxed">{currentExercise.text}</p>
          </article>}
          <QuestionList exercise={currentExercise} answers={draft.answers} disabled={disabled}
            onChange={answer} exam={{ numberOffset, onFocus: (question) => updateProgress({ question }, true) }} />
        </div>}
        {currentTask && <WritingEditor task={currentTask} value={draft.answers[currentTask.id] ?? ""} disabled={disabled}
          onChange={(value) => answer(currentTask.id, value)} />}
        {!currentTask && !currentExercise && <p className={`${panel} text-sm text-muted`}>Chưa tải được nội dung phần thi.</p>}
      </section>

      <footer className={`${panel} flex flex-wrap items-center justify-between gap-3`}>
        <p className="text-sm text-muted">
          {skill === "writing" ? `${writingContent.length - blankTasks}/${writingContent.length} bài có nội dung` : `${questionIds.length - unanswered}/${questionIds.length} câu đã trả lời`}
        </p>
        <button type="button" disabled={busy || !totalParts} className={primaryButton} onClick={() => dialog.current?.showModal()}>
          Nộp bài {skills[skill].name}
        </button>
      </footer>
      <dialog ref={dialog} className="fixed inset-0 m-auto w-[min(calc(100%-2rem),30rem)] rounded-[26px] bg-cream p-6 text-navy-deep shadow-xl backdrop:bg-navy-deep/50" aria-labelledby="exam-confirm-title">
        <h2 id="exam-confirm-title" className="text-xl font-bold">Nộp phần {skills[skill].name}?</h2>
        <p className="mt-2 text-sm leading-relaxed text-muted">
          {skill === "writing" ? `Cả hai task sẽ được nộp cùng lúc. ${blankTasks ? `Còn ${blankTasks} task bỏ trống. ` : ""}`
            : `${questionIds.length} câu sẽ được nộp cùng lúc. ${unanswered ? `Còn ${unanswered} câu bỏ trống. ` : ""}`}
          Phần thi sẽ được khóa sau khi nộp.
        </p>
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button type="button" className={secondaryButton} onClick={() => dialog.current?.close()}>Quay lại bài làm</button>
          <button type="button" className={primaryButton} onClick={() => { dialog.current?.close(); void perform("submit"); }}>Xác nhận nộp</button>
        </div>
      </dialog>
    </div>
  );
}

function WritingEditor({ task, value, disabled, onChange }: {
  task: WritingTask; value: string; disabled: boolean; onChange: (value: string) => void;
}) {
  const image = safeImageAddress(task.image_url);
  const isTaskOne = task.task === "task1";
  return (
    <div className="grid items-start gap-4 xl:grid-cols-2">
      <article className="glass-paper rounded-[26px] px-5 py-6 sm:px-7">
        <h3 className="text-xl font-bold">{task.title}</h3>
        <p className="mt-2 text-sm text-muted">Gợi ý {isTaskOne ? 20 : 40} phút · Tối thiểu {isTaskOne ? 150 : 250} từ</p>
        <p className="mt-4 whitespace-pre-wrap text-[15px] leading-relaxed">{task.prompt}</p>
        {image && <Image src={image} unoptimized width={1000} height={650} className="mt-4 h-auto w-full rounded-xl"
          alt="Hình minh họa đề Writing Task 1" />}
      </article>
      <div className="glass-paper flex flex-col gap-3 rounded-[26px] px-5 py-6 sm:px-7">
        <div className="flex justify-between gap-2 text-sm">
          <label htmlFor="exam-essay" className="font-semibold">Bài viết</label>
          <span className="text-muted">{countWords(value)} từ</span>
        </div>
        <textarea id="exam-essay" value={value} disabled={disabled} maxLength={ESSAY_LIMIT} spellCheck={false}
          onChange={(event) => onChange(event.target.value)} className="min-h-[23rem] resize-y rounded-xl border border-navy/20 bg-white px-4 py-3 text-[15px] leading-relaxed" />
      </div>
    </div>
  );
}
