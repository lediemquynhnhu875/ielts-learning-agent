"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ChevronLeftIcon, MicIcon } from "@/components/icons";
import { EstimateNote, Panel, SkillTile, pillClass } from "@/components/ui";
import { formatBand } from "@/lib/format";
import { storageGet, storageSet } from "@/lib/storage";
import { getSpeaking, startSpeaking, type SpeakingSnapshot } from "@/lib/api/speaking";
import { mockProfile, type LearnerProfile } from "@/mock-data/learner";
import type { SpeakingExercise } from "@/mock-data/speaking";
import { SpeakingRoom } from "./speaking-room";

type Mode = "voice" | "text";

const parts = [
  { part: "Part 1", time: "4–5 phút", line: "Vài câu ngắn về chủ đề quen thuộc." },
  { part: "Part 2", time: "1 phút chuẩn bị · nói tối đa 2 phút", line: "Cue card hiện khi tới phần này; có ô ghi chú lúc chuẩn bị. Giám khảo hỏi 1–2 câu chốt." },
  { part: "Part 3", time: "4–5 phút", line: "Câu hỏi đào sâu nối từ chính câu trả lời của bạn: hỏi lý do, so sánh, giả định, phản biện." },
];

const MODES = [
  ["voice", "Thi thử ghi âm", "Hai giám khảo chấm từ câu trả lời. Góp ý phát âm cần đồng ý gửi audio tới Azure."],
  ["text", "Luyện gõ chữ", "Không phải thi thử. Không chấm Pronunciation, band ghi \"tạm tính\"."],
] as const;

/**
 * Màn bắt đầu và phòng Speaking trong UI Next.js, gọi agent qua proxy.
 * Giữ cue card của thẻ; thi thử chỉ ghi âm, gõ chữ là phiên luyện tập (ui-rules #5).
 * `exam`: mở từ trang Thi thử, chỉ có ghi âm và lưu phiên riêng với phiên luyện ở Kho đề.
 */
export function SpeakingStart({ exercise, exam = false }: { exercise: SpeakingExercise; exam?: boolean }) {
  const [snapshot, setSnapshot] = useState<SpeakingSnapshot | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const locked = useRef(false);
  const sessionKey = `${exam ? "speaking-mock-session" : "speaking-session"}:${exercise.id}`;
  const [mode, setMode] = useState<Mode>("voice");
  const [saveAudio, setSaveAudio] = useState(mockProfile.saveAudio);
  const [mic, setMic] = useState<"unknown" | "checking" | "ok" | "denied" | "missing">("unknown");

  useEffect(() => {
    let cancelled = false;
    const saved = storageGet(sessionKey);
    const restore = async () => {
      try {
        if (saved) {
          const result = await getSpeaking(saved);
          if (result.session.topic_id !== exercise.cueCardId) throw new Error("Phiên đã lưu không thuộc chủ đề này.");
          if (!cancelled) setSnapshot(result);
        }
      } catch (error) {
        if (!cancelled) setError(error instanceof Error ? error.message : "Chưa mở lại được phiên đã lưu.");
      } finally {
        if (!cancelled) setBusy(false);
      }
    };
    void restore();
    return () => { cancelled = true; };
  }, [sessionKey, exercise.cueCardId]);

  useEffect(() => {
    try {
      const stored = JSON.parse(storageGet("learner-profile") ?? "{}") as Partial<LearnerProfile>;
      // eslint-disable-next-line react-hooks/set-state-in-effect -- đọc cài đặt đã lưu sau khi mount
      if (typeof stored.saveAudio === "boolean") setSaveAudio(stored.saveAudio);
    } catch {
      // Dùng mặc định.
    }
  }, []);

  const checkMic = async () => {
    if (!navigator.mediaDevices?.getUserMedia) return setMic("missing");
    setMic("checking");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
      setMic("ok");
    } catch (error) {
      setMic(error instanceof DOMException && error.name === "NotFoundError" ? "missing" : "denied");
    }
  };

  function update(next: SpeakingSnapshot) {
    storageSet(sessionKey, next.session.id);
    setSnapshot(next);
  }

  async function enter() {
    if (locked.current) return;
    locked.current = true;
    setBusy(true); setError("");
    try { update(await startSpeaking(exercise.cueCardId, mode, saveAudio)); }
    catch (error) { setError(error instanceof Error ? error.message : "Không bắt đầu được phiên Speaking."); }
    finally { locked.current = false; setBusy(false); }
  }

  if (snapshot) return <SpeakingRoom key={`${snapshot.session.id}:${snapshot.session.current_question?.question_id ?? "finished"}`} exercise={exercise} snapshot={snapshot} onUpdate={update} onNew={() => { storageSet(sessionKey, ""); setSnapshot(null); }} />;
  const micLine = {
    unknown: "Chưa kiểm tra micro.",
    checking: "Đang xin quyền micro…",
    ok: "Micro hoạt động.",
    denied: exam
      ? "Trình duyệt chưa cho dùng micro. Cho phép ở biểu tượng ổ khóa trên thanh địa chỉ; thi thử cần micro."
      : "Trình duyệt chưa cho dùng micro. Cho phép ở biểu tượng ổ khóa trên thanh địa chỉ, hoặc chọn Luyện gõ chữ.",
    missing: exam
      ? "Không tìm thấy micro. Thi thử cần micro; không có micro thì luyện gõ chữ ở Kho đề."
      : "Không tìm thấy micro. Có thể chọn Luyện gõ chữ: band ghi \"tạm tính\", không chấm Pronunciation.",
  }[mic];

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center gap-4 px-1">
        <Link href={exam ? "/mock" : "/exercises"} aria-label={exam ? "Về Thi thử" : "Về Kho đề"} className="glass grid size-11 place-items-center rounded-full focus-visible:outline-2 focus-visible:outline-navy">
          <ChevronLeftIcon size={18} />
        </Link>
        <SkillTile skill="speaking" size={44} />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[26px] font-extrabold tracking-tight">
            {exam && "Thi thử · "}Speaking: {exercise.title}
          </h1>
          <p className="text-sm text-muted">
            Part 1–3 · chủ đề {exercise.topic}
            {exercise.targetBand !== null && <> · band đề {formatBand(exercise.targetBand)}</>}
          </p>
        </div>
      </header>

      <div className="grid grid-cols-1 items-start gap-5 min-[1150px]:grid-cols-[minmax(0,1fr)_380px]">
        <Panel title="Cấu trúc phiên thi">
          <ol className="flex flex-col gap-3">
            {parts.map((p) => (
              <li key={p.part} className="glass-card rounded-[20px] px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-skill-speaking px-3 py-1 text-xs font-semibold text-cream">{p.part}</span>
                  <span className="text-sm text-muted">{p.time}</span>
                </div>
                <p className="mt-1.5 text-sm">{p.line}</p>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-sm text-muted">
            Có thể tạm dừng và tiếp tục; tiến độ lưu sau mỗi câu. Câu trả lời quá ngắn sẽ được hỏi gợi mở thêm.
          </p>
        </Panel>

        <Panel title="Bắt đầu">
          <div className="flex flex-col gap-4">
            <fieldset>
              <legend className="mb-1.5 text-sm font-semibold">Loại phiên</legend>
              <div className="flex flex-col gap-2">
                {MODES.filter(([value]) => !exam || value === "voice").map(([value, label, line]) => (
                  <label
                    key={value}
                    className={`flex cursor-pointer items-start gap-3 rounded-[16px] px-3 py-2.5 has-focus-visible:outline-2 has-focus-visible:outline-navy ${
                      mode === value ? "bg-white/85" : "bg-white/40"
                    }`}
                  >
                    <input type="radio" name="mode" value={value} checked={mode === value} onChange={() => setMode(value)} className="mt-1 accent-navy" />
                    <span>
                      <b className="text-sm">{label}</b>
                      <span className="block text-xs text-muted">{line}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>

            {mode === "voice" && (
              <>
                <div className="flex flex-col gap-2">
                  <button type="button" className={`${pillClass("glass")} self-start`} onClick={checkMic} disabled={mic === "checking"}>
                    <MicIcon size={16} /> Kiểm tra micro
                  </button>
                  <p role="status" className={`text-sm ${mic === "denied" || mic === "missing" ? "text-status-rejected-text" : "text-muted"}`}>
                    {micLine}
                  </p>
                </div>
                <label className="flex items-start gap-3 text-sm">
                  <input type="checkbox" checked={saveAudio} onChange={(e) => setSaveAudio(e.target.checked)} className="mt-0.5 size-5 accent-navy" />
                  <span>
                    Lưu audio để nghe lại
                    <span className="block text-xs text-muted">Không bật thì chỉ lưu transcript. Đổi mặc định ở Cài đặt.</span>
                  </span>
                </label>
              </>
            )}

            <button type="button" disabled={busy} onClick={() => void enter()} className={pillClass("orange")}>
              {busy ? "Đang mở phiên…" : "Bắt đầu Speaking"}
            </button>
            {error && <p role="alert" className="text-sm text-status-rejected-text">{error}</p>}
            {error && storageGet(sessionKey) && <button type="button" className={pillClass("glass")} disabled={busy} onClick={() => {
              const saved = storageGet(sessionKey); if (!saved) return;
              setBusy(true); setError("");
              void getSpeaking(saved).then(update).catch((error: Error) => setError(error.message)).finally(() => setBusy(false));
            }}>Mở lại phiên đã lưu</button>}
            <p className="text-xs text-muted">Tiến độ được lưu để tiếp tục ngay trên giao diện này.</p>
            <EstimateNote />
          </div>
        </Panel>
      </div>
    </div>
  );
}
