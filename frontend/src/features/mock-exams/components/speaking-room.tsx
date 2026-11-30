"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import { ChevronLeftIcon, MicIcon } from "@/components/icons";
import { formatClock } from "@/features/writing/text";
import { ApiError } from "@/lib/api/errors";
import {
  actOnSpeaking, loadSpeaking, loadSpeakingTopics, setSpeakingConsent, submitSpeakingAudio,
  type SpeakingAction, type SpeakingSnapshot,
} from "@/features/mock-exams/speaking-api";
import { errorMessage, primaryButton, secondaryButton } from "@/features/mock-exams/shared";

const parts = ["part1", "part2", "part3"] as const;
const card = "glass-card min-w-0 rounded-[20px] p-4 sm:p-5";
const compactButton = "inline-flex min-h-9 items-center justify-center gap-2 rounded-full px-3 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy disabled:cursor-not-allowed disabled:opacity-55";
const audioLimit = 24 * 1024 * 1024;

export function SpeakingRoom({ id, examId, syncing, onSync }: {
  id: string | null; examId: string; syncing: boolean; onSync: () => void;
}) {
  const [snapshot, setSnapshot] = useState<SpeakingSnapshot>();
  const [topics, setTopics] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [started, setStarted] = useState(false);
  const [saveAudio, setSaveAudio] = useState(false);
  const [pronunciation, setPronunciation] = useState(false);
  const [vocabulary, setVocabulary] = useState("");
  const [notes, setNotes] = useState("");
  const [recordingAt, setRecordingAt] = useState<number>();
  const [draft, setDraft] = useState<{ file: Blob; url: string; questionId: string }>();
  const [receivedAt, setReceivedAt] = useState(0);
  const [now, setNow] = useState(0);
  const operation = useRef(false);
  const mounted = useRef(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const automaticDeadline = useRef<number | null>(null);
  const session = snapshot?.session;
  const question = session?.current_question;
  const paused = session?.status === "paused";
  const finished = session?.status === "finished";
  const speaking = session?.phase === "speaking";
  const longTurn = question?.kind === "long_turn";
  const isRecording = recordingAt !== undefined;
  const currentDraft = draft?.questionId === question?.question_id ? draft : undefined;
  const elapsed = (session?.elapsed_seconds ?? 0) + (started && session?.status === "in_progress" ? Math.max(0, Math.floor((now - receivedAt) / 1000)) : 0);
  const remaining = paused ? session?.part_time_left : session?.phase_deadline != null
    ? Math.max(0, Math.ceil(session.phase_deadline - now / 1000)) : null;
  const recordedSeconds = recordingAt === undefined ? 0 : Math.max(0, Math.floor((now - recordingAt) / 1000));

  const accept = useCallback((data: SpeakingSnapshot) => {
    if (data.session.uc09_mock_session_id !== examId) throw new Error("Phòng Speaking không thuộc lượt thi này.");
    const timestamp = Date.now();
    setReceivedAt(timestamp);
    setNow(timestamp);
    setSnapshot(data);
  }, [examId]);

  const restore = useCallback((data: SpeakingSnapshot) => {
    accept(data);
    setSaveAudio(data.session.save_audio);
    if (data.session.status !== "in_progress" || data.session.speaking_turns.length || data.session.version > 0) setStarted(true);
  }, [accept]);

  const releaseMic = useCallback(() => {
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    mounted.current = true;
    if (id) {
      void loadSpeaking(id, controller.signal).then((data) => {
        if (!controller.signal.aborted) restore(data);
      }).catch((err: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(err));
      });
      void loadSpeakingTopics(controller.signal).then(({ cards }) => {
        if (!controller.signal.aborted) setTopics(Object.fromEntries(cards.map(({ id, title }) => [id, title])));
      }).catch(() => { /* The current question is still available without the topic title. */ });
    }
    return () => {
      mounted.current = false;
      controller.abort();
      if (recorder.current) {
        recorder.current.onstop = null;
        recorder.current.onerror = null;
        if (recorder.current.state === "recording") recorder.current.stop();
      }
      releaseMic();
    };
  }, [id, releaseMic, restore]);

  const reload = useCallback(async () => {
    if (id) restore(await loadSpeaking(id));
  }, [id, restore]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (finished) onSync();
  }, [finished, onSync]);

  useEffect(() => {
    if (draft) return () => URL.revokeObjectURL(draft.url);
  }, [draft]);

  useEffect(() => {
    if (!currentDraft && !isRecording) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [currentDraft, isRecording]);

  const run = useCallback(async (task: () => Promise<void>) => {
    if (operation.current) return;
    operation.current = true;
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (err) {
      if (!mounted.current) return;
      if (err instanceof ApiError && err.status === 409) await reload().catch(() => {});
      setError(errorMessage(err));
    } finally {
      operation.current = false;
      if (mounted.current) setBusy(false);
    }
  }, [reload]);

  const act = useCallback(async (action: SpeakingAction) => {
    if (id && session) accept(await actOnSpeaking(id, action, session.version));
  }, [accept, id, session]);

  const getMicrophone = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      throw new Error("Trình duyệt không hỗ trợ micro. Bạn có thể chọn file audio.");
    }
    if (!stream.current?.getAudioTracks().some((track) => track.readyState === "live")) {
      const acquired = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => {
        throw new Error("Không mở được micro. Hãy kiểm tra quyền truy cập hoặc chọn file audio.");
      });
      if (!mounted.current) {
        acquired.getTracks().forEach((track) => track.stop());
        return null;
      }
      stream.current = acquired;
    }
    return stream.current;
  }, []);

  const record = useCallback(async () => {
    if (!question) return;
    try {
      const microphone = await getMicrophone();
      if (!microphone) return;
      if (longTurn && !speaking) await act("speak");
      if (!mounted.current) return;
      microphone.getAudioTracks().forEach((track) => { track.enabled = true; });
      const mimeType = ["audio/webm;codecs=opus", "audio/mp4"].find((type) => MediaRecorder.isTypeSupported(type));
      const capture = new MediaRecorder(microphone, mimeType ? { mimeType } : undefined);
      const chunks: Blob[] = [];
      recorder.current = capture;
      capture.ondataavailable = ({ data }) => { if (data.size) chunks.push(data); };
      capture.onstop = () => {
        releaseMic();
        setRecordingAt(undefined);
        recorder.current = null;
        const file = new Blob(chunks, { type: capture.mimeType });
        if (file.size && file.size <= audioLimit) {
          setDraft({ file, url: URL.createObjectURL(file), questionId: question.question_id });
        } else {
          setError(file.size ? "Audio vượt giới hạn 24 MB." : "Bản thu trống. Hãy thu lại.");
        }
      };
      capture.onerror = () => {
        capture.onstop = null;
        releaseMic();
        recorder.current = null;
        setRecordingAt(undefined);
        setError("Ghi âm bị gián đoạn. Hãy thu lại.");
      };
      capture.start(250);
      setRecordingAt(Date.now());
    } catch (err) {
      releaseMic();
      throw err;
    }
  }, [act, getMicrophone, longTurn, question, releaseMic, speaking]);

  useEffect(() => {
    if (isRecording && (recordedSeconds >= (longTurn ? 120 : 180) || (longTurn && speaking && remaining === 0))) {
      if (recorder.current?.state === "recording") recorder.current.stop();
    }
    const deadline = session?.phase_deadline;
    if (!busy && !paused && longTurn && session?.phase === "preparing" && remaining === 0 &&
        deadline && automaticDeadline.current !== deadline) {
      automaticDeadline.current = deadline;
      void run(stream.current ? record : () => act("speak"));
    }
  }, [act, busy, isRecording, longTurn, paused, record, recordedSeconds, remaining, run, session, speaking]);

  function selectFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !question) return;
    if (!file.size || file.size > audioLimit) {
      setError("Audio trống hoặc vượt giới hạn 24 MB.");
      return;
    }
    setError("");
    setDraft({ file, url: URL.createObjectURL(file), questionId: question.question_id });
  }

  async function submit() {
    if (!id || !session || !question || !currentDraft) return;
    const count = session.speaking_turns.length;
    if ((session.part === "part3" || count + 1 >= session.turn_limit) &&
        !window.confirm("Gửi câu trả lời này? Nếu đây là câu cuối, phần Speaking sẽ được nộp.")) return;
    const key = `speaking-request:${id}:${question.question_id}`;
    const requestId = sessionStorage.getItem(key) ?? crypto.randomUUID();
    sessionStorage.setItem(key, requestId);
    const { file } = currentDraft;
    const form = new FormData();
    form.append("audio", file, file instanceof File ? file.name : file.type.includes("mp4") ? "answer.m4a" : "answer.webm");
    form.append("question_id", question.question_id);
    form.append("request_id", requestId);
    form.append("version", String(session.version));
    form.append("vocabulary", vocabulary.trim());
    form.append("pronunciation_consent", String(pronunciation));
    accept(await submitSpeakingAudio(id, form));
    sessionStorage.removeItem(key);
    releaseMic();
    setDraft(undefined);
    setNotes("");
  }

  const topic = session && topics[session.topic_id];
  const locked = busy || paused || isRecording;
  return (
    <section className="min-w-0 space-y-3" aria-label="Phần thi Speaking">
      <header className="flex items-center gap-3">
        <Link href="/mock" aria-label="Về Thi thử"
          className="grid size-10 shrink-0 place-items-center rounded-full bg-white/70 text-navy hover:bg-white">
          <ChevronLeftIcon size={17} />
        </Link>
        <span className="grid size-10 shrink-0 place-items-center rounded-2xl bg-skill-speaking text-cream"><MicIcon size={22} /></span>
        <div className="min-w-0">
          <h1 className="break-words text-xl font-extrabold tracking-tight sm:text-2xl">{topic ? `Speaking: ${topic}` : "Speaking"}</h1>
          <p className="mt-0.5 text-sm text-muted">Thi thử ghi âm</p>
        </div>
      </header>
      {error && <p role="alert" className={`${card} text-sm text-status-rejected-text`}>{error}</p>}
      {!id ? <p role="alert" className={`${card} text-sm`}>Phòng thi Speaking chưa tải được.</p>
        : !session ? (
          <div className={card}>
            {error ? <button className={primaryButton} disabled={busy} onClick={() => void run(reload)}>Thử lại</button>
              : <p role="status" className="text-sm text-muted">Đang mở phòng thi Speaking…</p>}
          </div>
        ) : finished ? <p role="status" className={`${card} text-sm`}>Đã nộp Speaking. Đang cập nhật kết quả.</p>
        : !started ? (
          <div className={`${card} max-w-xl space-y-3`}>
            <label className="flex items-start gap-2 text-sm font-medium">
              <input className="mt-1 accent-navy" type="checkbox" checked={saveAudio} onChange={(event) => setSaveAudio(event.target.checked)} />
              Đồng ý lưu bản thu để giáo viên nghe và chấm phát âm
            </label>
            <p className="text-xs text-muted">Giáo viên cần bản thu để xác nhận điểm phát âm sau lượt thi.</p>
            {snapshot?.capabilities.stt_ready === false && <p className="text-sm text-status-rejected-text">Dịch vụ chép lời chưa sẵn sàng.</p>}
            <button className={primaryButton} disabled={busy} onClick={() => void run(async () => {
              accept(await setSpeakingConsent(id, saveAudio));
              setStarted(true);
            })}>Bắt đầu thi thử →</button>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <ol aria-label="Các phần thi Speaking" className="flex gap-1.5">
                {parts.map((part, index) => <li key={part} aria-current={session.part === part ? "step" : undefined}
                  className={`rounded-full px-3 py-2 text-xs font-semibold ${session.part === part ? "bg-navy text-cream" : "bg-white/65 text-navy-deep"}`}>
                  Part {index + 1}
                </li>)}
              </ol>
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="text-xs tabular-nums text-muted">Đã lưu · {session.speaking_turns.length} câu · {formatClock(elapsed)}</span>
                <button className={`${compactButton} border border-navy/20 bg-white/70 text-navy enabled:hover:bg-white`} disabled={busy || isRecording}
                  onClick={() => void run(async () => { await act(paused ? "resume" : "pause"); releaseMic(); })}>
                  {paused ? "Tiếp tục phiên" : "Tạm dừng"}
                </button>
              </div>
            </div>
            <div className="grid items-start gap-3 min-[720px]:grid-cols-[minmax(0,55fr)_minmax(0,45fr)]">
              <section className={card}>
                <h2 className="mb-3 text-sm font-bold">Câu hỏi hiện tại</h2>
                <div className="space-y-2 rounded-xl bg-white/85 px-4 py-3">
                  <p className="text-base font-bold sm:text-lg" lang="en">{question?.text}</p>
                  {!!question?.points?.length && <ul lang="en" className="list-disc pl-5 text-sm">{question.points.map((point) => <li key={point}>{point}</li>)}</ul>}
                  {question?.explain && <p className="text-sm text-muted" lang="en">{question.explain}</p>}
                </div>
                {longTurn && (
                  <div className="mt-3 space-y-3">
                    <p className="text-sm font-semibold tabular-nums">{speaking ? "Thời gian nói" : "Chuẩn bị / nói"} · {remaining == null ? "01:00 / 02:00" : formatClock(remaining)}</p>
                    <textarea className="w-full rounded-xl border border-navy/20 bg-white/75 p-3 text-sm" maxLength={1200}
                      placeholder="Ghi chú chuẩn bị" aria-label="Ghi chú chuẩn bị" disabled={paused} value={notes} onChange={(event) => setNotes(event.target.value)} />
                    {session.phase === "ready" && <button className={secondaryButton} disabled={locked} onClick={() => void run(async () => {
                      try {
                        const microphone = await getMicrophone();
                        if (!microphone) return;
                        microphone.getAudioTracks().forEach((track) => { track.enabled = false; });
                        await act("prepare");
                      } catch (err) {
                        releaseMic();
                        throw err;
                      }
                    })}>Bắt đầu chuẩn bị</button>}
                  </div>
                )}
              </section>
              <section className={`${card} space-y-3`}>
                <h2 className="text-sm font-bold">Câu trả lời</h2>
                {session.mode !== "voice" ? <button className={primaryButton} disabled={locked} onClick={() => void run(() => act("use_voice"))}>Chuyển sang ghi âm</button> : (
                  <>
                    <div className="flex items-center gap-2">
                      <button className={`${compactButton} bg-navy text-cream enabled:hover:bg-navy-deep`} disabled={busy || paused}
                        onClick={() => {
                          if (!isRecording) void run(record);
                          else if (recorder.current?.state === "recording") recorder.current.stop();
                        }}>
                        <MicIcon size={15} />{isRecording ? "Dừng ghi âm" : "Bắt đầu ghi âm"}
                      </button>
                      <span className="text-xs tabular-nums">{formatClock(recordedSeconds)}</span>
                    </div>
                    <label className="block space-y-1 text-xs text-muted">
                      <span className="block font-semibold text-navy-deep">Hoặc chọn file audio</span>
                      <input type="file" accept="audio/*,.webm,.m4a,.mp4,.ogg,.wav,.mp3,.flac" disabled={locked} onChange={selectFile}
                        className="block w-full text-xs file:mr-2 file:rounded-lg file:border file:border-navy/20 file:bg-white/80 file:px-2 file:py-1 file:font-semibold" />
                      <span className="block">Tối đa 24 MB.</span>
                    </label>
                    {currentDraft && !isRecording && <audio className="w-full" aria-label="Nghe lại câu trả lời" controls src={currentDraft.url} />}
                    <p className="text-xs text-muted" role="status">{isRecording ? "Đang ghi âm…" : currentDraft ? "Đã có bản thu cho câu này." : "Chưa có bản thu."}</p>
                    <label className="flex items-start gap-2 text-xs text-muted">
                      <input type="checkbox" className="mt-0.5 accent-navy" disabled={locked || !snapshot?.capabilities.pronunciation?.configured}
                        checked={pronunciation} onChange={(event) => setPronunciation(event.target.checked)} />
                      Gửi bản thu tới Azure để nhận góp ý phát âm
                    </label>
                    <button className={`${compactButton} w-full bg-orange text-navy-deep enabled:hover:bg-orange-light`}
                      disabled={locked || !currentDraft} onClick={() => void run(submit)}>
                      {busy ? "Đang xử lý…" : "Gửi câu trả lời →"}
                    </button>
                    <p className="text-xs text-muted">{paused ? "Đã tạm dừng. Bạn có thể tiếp tục sau." : `Đã lưu ${session.speaking_turns.length} câu trả lời.`}</p>
                    <details className="text-xs text-muted">
                      <summary className="cursor-pointer">Tùy chọn thêm</summary>
                      <label className="mt-2 block">Từ vựng gợi ý cho chép lời
                        <input className="mt-1 block w-full rounded-lg border border-navy/20 bg-white/75 px-2 py-1" maxLength={400}
                          disabled={locked} value={vocabulary} onChange={(event) => setVocabulary(event.target.value)} />
                      </label>
                    </details>
                  </>
                )}
              </section>
            </div>
            {session.notice && <p role="status" className="text-sm text-muted">{session.notice}</p>}
          </>
        )}
      {id && <button disabled={syncing} className="ml-auto block text-sm font-medium text-navy hover:underline" onClick={onSync}>Kiểm tra trạng thái nộp bài</button>}
    </section>
  );
}
