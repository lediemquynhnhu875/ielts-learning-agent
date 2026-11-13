"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ChevronLeftIcon } from "@/components/icons";
import { BandValue, EstimateNote, Panel, SkillTile, pillClass } from "@/components/ui";
import { assessSpeaking, getSpeaking, speakingAction, submitSpeaking, type SpeakingEvidence, type SpeakingSnapshot } from "@/lib/api/speaking";
import { storageGet, storageSet } from "@/lib/storage";
import type { SpeakingExercise } from "@/mock-data/speaking";
import { SpeakingAudio } from "./speaking-audio";

const labels: Record<string, string> = { FC: "Fluency & Coherence", LR: "Lexical Resource", GRA: "Grammatical Range & Accuracy", PR: "Pronunciation" };

export function SpeakingRoom({ exercise, snapshot, onUpdate, onNew }: {
  exercise: SpeakingExercise; snapshot: SpeakingSnapshot; onUpdate: (next: SpeakingSnapshot) => void; onNew: () => void;
}) {
  const session = snapshot.session;
  const question = session.current_question;
  const locked = useRef(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [recording, setRecording] = useState(false);
  const [consent, setConsent] = useState(false);
  const [confirmNew, setConfirmNew] = useState(false);
  const newDialog = useRef<HTMLDialogElement | null>(null);
  const [notes, setNotes] = useState("");
  const [remaining, setRemaining] = useState(session.part_time_left);
  const requestId = useRef<{ question: string; id: string; input: string | File } | null>(null);
  const [evidence, setEvidence] = useState<SpeakingEvidence | null>(null);
  const answerNodes = useRef<Record<string, HTMLDivElement | null>>({});
  const notesKey = `speaking-notes:${session.id}`;

  useEffect(() => {
    if (confirmNew) newDialog.current?.showModal();
  }, [confirmNew]);

  useEffect(() => {
    setNotes(storageGet(notesKey) ?? ""); // eslint-disable-line react-hooks/set-state-in-effect -- restore browser draft
  }, [notesKey]);

  useEffect(() => {
    setRemaining(session.part_time_left); // eslint-disable-line react-hooks/set-state-in-effect -- synchronize server clock snapshot
    if (session.part_time_left === null || session.status !== "in_progress") return;
    const deadline = Date.now() + session.part_time_left * 1000;
    const timer = setInterval(() => setRemaining(Math.max(0, Math.ceil((deadline - Date.now()) / 1000))), 1000);
    return () => clearInterval(timer);
  }, [session.version, session.part_time_left, session.status]);

  async function run(message: string, task: () => Promise<SpeakingSnapshot>) {
    if (locked.current) return;
    locked.current = true;
    setBusy(message);
    setError("");
    try { onUpdate(await task()); }
    catch (error) { setError(error instanceof Error ? error.message : "Không kết nối được phiên Speaking."); }
    finally { locked.current = false; setBusy(""); }
  }

  function submit() {
    const input = session.mode === "text" ? text.trim() : file;
    if (!input || !question) return;
    if (!requestId.current || requestId.current.question !== question.question_id || requestId.current.input !== input) {
      requestId.current = { question: question.question_id, id: crypto.randomUUID(), input };
    }
    const id = requestId.current.id;
    void run(session.mode === "voice" ? "Đang nhận dạng câu trả lời, thường mất 10–60 giây…" : "Đang lưu câu trả lời…", async () => {
      const next = await submitSpeaking(snapshot, input, id, consent);
      requestId.current = null;
      setText(""); setFile(null);
      return next;
    });
  }

  const disabled = Boolean(busy) || session.status !== "in_progress";
  const longTurn = question?.kind === "long_turn";
  const answerDisabled = disabled || Boolean(longTurn && session.phase !== "speaking");
  const assessment = session.assessment;
  const provisional = session.mode === "text" || assessment?.status === "provisional";

  return <div className="flex flex-col gap-5">
    <header className="flex flex-wrap items-center gap-4 px-1">
      <Link href="/exercises" aria-label="Về Kho đề" className="glass grid size-11 place-items-center rounded-full"><ChevronLeftIcon size={18} /></Link>
      <SkillTile skill="speaking" size={44} />
      <div className="min-w-0 flex-1"><h1 className="text-[26px] font-extrabold tracking-tight">Speaking: {exercise.title}</h1><p className="text-sm text-muted">{session.mode === "text" ? "Luyện gõ chữ, điểm tạm tính" : "Thi thử ghi âm"}</p></div>
      {assessment && <div className="glass rounded-2xl px-5 py-2 text-center"><p className="text-xs text-muted">Điểm ước lượng</p><BandValue band={assessment.overall_band} className="text-3xl" /></div>}
    </header>

    <div className="flex flex-wrap items-center justify-between gap-3">
      <ol aria-label="Các phần Speaking" className="flex gap-2">{["part1", "part2", "part3"].map((part, i) => <li key={part} aria-current={session.part === part ? "step" : undefined} className={`rounded-full px-4 py-2 text-sm font-semibold ${session.part === part ? "bg-navy text-cream" : "glass"}`}>Part {i + 1}</li>)}</ol>
      <div className="flex flex-wrap gap-2">
        {session.status === "finished" && <button type="button" className={pillClass("glass")} disabled={Boolean(busy)} onClick={() => void run("Đang cập nhật kết quả…", () => getSpeaking(session.id))}>Cập nhật kết quả</button>}
        {session.status !== "finished" && <button type="button" className={pillClass("glass")} disabled={Boolean(busy) || recording} onClick={() => void run("Đang lưu trạng thái…", () => speakingAction(snapshot, session.status === "paused" ? "resume" : "pause"))}>{session.status === "paused" ? "Tiếp tục" : "Tạm dừng"}</button>}
        <button type="button" className={pillClass("glass")} disabled={Boolean(busy) || recording} onClick={() => setConfirmNew(true)}>Bắt đầu phiên mới</button>
      </div>
    </div>

    {session.status === "paused" && <Panel><p role="status">Phiên đang tạm dừng. Bấm Tiếp tục để trả lời câu hỏi hiện tại.</p><button type="button" className={`${pillClass("orange")} mt-3`} disabled={Boolean(busy)} onClick={() => void run("Đang tiếp tục…", () => speakingAction(snapshot, "resume"))}>Tiếp tục</button></Panel>}
    {session.notice && <p role="status" className="text-sm text-muted">{session.notice}</p>}

    {session.status !== "finished" && question && <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(320px,0.8fr)]">
      <Panel title={longTurn ? "Cue card" : "Câu hỏi hiện tại"} className="max-h-[36dvh] overflow-y-auto lg:sticky lg:top-5 lg:max-h-[calc(100dvh-260px)]">
        <p className="glass-paper rounded-[20px] p-5 text-xl font-semibold leading-relaxed">{question.text}</p>
        {question.points?.length ? <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">{question.points.map((point) => <li key={point}>{point}</li>)}</ul> : null}
        {question.explain && <p className="mt-3 text-sm text-muted">{question.explain}</p>}
        {longTurn && <div className="mt-4 flex flex-wrap items-center gap-2">
          {session.phase === "ready" && <button type="button" className={pillClass("orange")} disabled={disabled} onClick={() => void run("Đang mở thời gian chuẩn bị…", () => speakingAction(snapshot, "prepare"))}>Chuẩn bị 1 phút</button>}
          {session.phase !== "speaking" && <button type="button" className={pillClass("navy")} disabled={disabled} onClick={() => void run("Đang bắt đầu phần nói…", () => speakingAction(snapshot, "speak"))}>Bắt đầu nói</button>}
          {remaining !== null && <span role="timer" className="glass rounded-full px-4 py-2 text-sm tabular-nums">{session.phase === "preparing" ? "Chuẩn bị" : "Thời gian nói"}: {remaining}s</span>}
        </div>}
        {longTurn && <label className="mt-4 block text-sm font-semibold">Ghi chú Part 2<textarea value={notes} disabled={disabled} onChange={(event) => { setNotes(event.target.value); storageSet(notesKey, event.target.value); }} rows={4} className="glass-paper mt-2 w-full rounded-2xl p-3 font-normal" placeholder="Ghi nhanh các ý bạn muốn nói…" /></label>}
      </Panel>
      <Panel title="Câu trả lời">
        {longTurn && session.phase !== "speaking" && <p className="mb-3 text-sm text-muted">Bấm Bắt đầu nói sau khi chuẩn bị xong.</p>}
        {session.mode === "text" ? <label className="block text-sm">Nhập câu trả lời bằng tiếng Anh<textarea rows={8} maxLength={16000} value={text} disabled={answerDisabled} onChange={(event) => setText(event.target.value)} className="glass-paper mt-2 w-full rounded-2xl p-4 text-base" /></label>
          : <SpeakingAudio key={question.question_id} disabled={answerDisabled} maxSeconds={longTurn ? 120 : 60} onFile={setFile} onRecording={setRecording} />}
        {session.mode === "voice" && snapshot.capabilities.pronunciation?.configured && <label className="mt-4 flex items-start gap-2 text-sm"><input type="checkbox" checked={consent} disabled={disabled || recording} onChange={(event) => setConsent(event.target.checked)} className="mt-1 accent-navy" /><span>Đồng ý gửi audio tới Azure để nhận góp ý phát âm<span className="block text-xs text-muted">Chỉ số Azure chưa quy đổi thành band IELTS.</span></span></label>}
        <button type="button" className={`${pillClass("orange")} mt-4 w-full`} disabled={answerDisabled || recording || (session.mode === "text" ? !text.trim() : !file)} onClick={submit}>Gửi câu trả lời</button>
        <p className="mt-3 text-xs text-muted">Đã lưu {snapshot.answers.length} câu trả lời. {session.mode === "voice" ? session.save_audio ? "Có lưu audio để nghe lại." : "Chỉ lưu transcript sau khi xử lý audio." : "Không chấm Pronunciation ở chế độ gõ chữ."}</p>
      </Panel>
    </div>}

    {session.status === "finished" && <>
      {!assessment && <Panel title="Bạn đã hoàn thành phiên Speaking"><p className="text-sm text-muted">Hai giám khảo sẽ chấm độc lập và đối chiếu dẫn chứng. Thường mất 1–3 phút.</p><button type="button" className={`${pillClass("orange")} mt-4`} disabled={Boolean(busy)} onClick={() => void run("Hai giám khảo đang chấm, thường mất 1–3 phút…", async () => { await assessSpeaking(session.id); return getSpeaking(session.id); })}>Chấm bài</button></Panel>}
      {assessment && <>
        <div aria-live="polite"><p className="font-semibold">{assessment.status === "pending_teacher" ? "Chờ giáo viên đối chiếu điểm và dẫn chứng." : provisional ? "Điểm tạm tính của phiên luyện tập." : "Đã chấm xong phiên Speaking."}</p><EstimateNote className="mt-2" /></div>
        {assessment.status !== "final" && assessment.grading_errors?.length ? <p role="status" className="text-sm text-muted">{assessment.grading_errors.join(" ")}</p> : null}
        <a className="self-start text-sm font-semibold underline" href="https://ielts.org/cdn/ielts-guides/ielts-speaking-band-descriptors.pdf" target="_blank" rel="noreferrer">Nguồn rubric Speaking chính thức</a>
        <div className="grid gap-4 sm:grid-cols-2">{assessment.criteria.map((criterion) => <Panel key={criterion.criterion} title={labels[criterion.criterion] ?? criterion.criterion} action={<BandValue band={criterion.band} reason={criterion.comment} className="text-2xl" />}>
          <p className="text-sm text-muted">Giám khảo A: <BandValue band={criterion.grader_bands?.A ?? null} /> <span className="mx-2">/</span> Giám khảo B: <BandValue band={criterion.grader_bands?.B ?? null} /></p>
          <p className="mt-3 text-sm leading-relaxed">{criterion.comment}</p>
          <div className="mt-3 flex flex-col gap-2">{criterion.evidence.map((item, i) => <button type="button" key={i} className="glass-card rounded-xl p-3 text-left text-sm hover:bg-white/80" onClick={() => { setEvidence(item); answerNodes.current[item.answer_id]?.scrollIntoView({ behavior: "smooth", block: "center" }); }}>“{item.quote}” <span className="block text-xs font-semibold text-muted">Xem trong câu trả lời</span></button>)}</div>
          {criterion.descriptor_refs?.length ? <p className="mt-3 break-words text-xs text-muted">Tham chiếu rubric: {criterion.descriptor_refs.join(", ")}</p> : null}
        </Panel>)}</div>
      </>}
      <Panel title="Xem lại câu trả lời"><div className="flex flex-col gap-4">{snapshot.answers.map((answer, index) => {
        const chars = Array.from(answer.response);
        const selected = evidence?.answer_id === answer.id && chars.slice(evidence.start_char, evidence.end_char).join("") === evidence.quote ? evidence : null;
        return <div key={answer.id} ref={(node) => { answerNodes.current[answer.id] = node; }} className="glass-paper scroll-mt-5 rounded-2xl p-4"><p className="mb-2 text-sm font-semibold">{index + 1}. {answer.question.text}</p><p className="whitespace-pre-wrap text-sm leading-relaxed">{selected ? <>{chars.slice(0, selected.start_char).join("")}<mark className="rounded bg-orange/50">{selected.quote}</mark>{chars.slice(selected.end_char).join("")}</> : answer.response}</p>{answer.audio_uri && <audio controls preload="none" className="mt-3 h-10 w-full" src={`/api/backend/speaking/sessions/${session.id}/audio/${answer.id}`} />}</div>;
      })}</div></Panel>
    </>}

    {busy && <p role="status" aria-live="polite" className="glass rounded-2xl px-4 py-3 text-sm">{busy}</p>}
    {error && <div role="alert" className="glass rounded-2xl p-4"><p className="text-sm text-status-rejected-text">{error}</p><button type="button" className={`${pillClass("glass")} mt-3`} disabled={Boolean(busy) || recording} onClick={() => void run("Đang tải lại phiên…", () => getSpeaking(session.id))}>Tải lại phiên</button></div>}
    {confirmNew && <dialog ref={newDialog} onCancel={() => setConfirmNew(false)} aria-labelledby="speaking-new-title" className="glass-paper fixed inset-0 m-auto max-w-md rounded-[26px] p-6 text-navy-deep backdrop:bg-navy/25"><h2 id="speaking-new-title" className="text-xl font-bold">Bắt đầu phiên mới?</h2><p className="mt-3 text-sm text-muted">Phiên hiện tại vẫn lưu ở backend. Bản ghi hoặc câu trả lời chưa gửi sẽ không được giữ.</p><div className="mt-5 flex flex-wrap gap-2"><button type="button" className={pillClass("glass")} onClick={() => setConfirmNew(false)} autoFocus>Quay lại</button><button type="button" className={pillClass("orange")} onClick={onNew}>Bắt đầu phiên mới</button></div></dialog>}
  </div>;
}
