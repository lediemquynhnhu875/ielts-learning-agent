"use client";

import { useEffect, useRef, useState } from "react";
import { HeadphonesIcon } from "@/components/icons";
import { getExamAudio, type ExamCredentials } from "@/features/mock-exams/api";
import { errorMessage, secondaryButton } from "@/features/mock-exams/shared";

type Props = {
  credentials: ExamCredentials;
  part: number;
  startOffset: number;
  disabled: boolean;
  onOffset: (offset: number) => void;
  onComplete: () => Promise<boolean>;
};

export function ExamAudio({ credentials, part, startOffset, disabled, onOffset, onComplete }: Props) {
  const { id, token } = credentials;
  const player = useRef<HTMLAudioElement>(null);
  const initialOffset = useRef(startOffset);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [ended, setEnded] = useState(false);
  const [finishing, setFinishing] = useState(false);

  useEffect(() => {
    if (part >= 4) return;
    const controller = new AbortController();
    let source = "";
    void getExamAudio({ id, token }, part, controller.signal).then((audio) => {
      if (controller.signal.aborted) return;
      source = URL.createObjectURL(audio);
      setUrl(source);
    }).catch((err: unknown) => {
      if (!controller.signal.aborted) setError(errorMessage(err));
    });
    return () => {
      controller.abort();
      if (source) URL.revokeObjectURL(source);
    };
  }, [id, token, part, reload]);

  useEffect(() => {
    if (disabled) player.current?.pause();
  }, [disabled]);

  async function play() {
    setError("");
    try {
      await player.current?.play();
    } catch {
      setError("Không phát được bản ghi. Kiểm tra thiết bị âm thanh rồi thử lại.");
    }
  }

  async function finish() {
    setEnded(true);
    setFinishing(true);
    const completed = await onComplete();
    if (!completed) setFinishing(false);
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-white/90 bg-white/65 px-4 py-3">
      <div className="flex items-center gap-3">
        <span className="grid size-9 place-items-center rounded-xl bg-navy text-cream"><HeadphonesIcon size={19} /></span>
        <div>
          <p className="text-sm font-bold">{part >= 4 ? "Đã nghe hết 4 phần" : `Bản ghi Part ${part + 1}`}</p>
          {part < 4 && <p className="text-xs text-muted">Mỗi bản ghi được phát một lần.</p>}
        </div>
      </div>
      {part < 4 && (
        <>
          {url && <audio
            ref={player}
            src={url}
            preload="auto"
            onLoadedMetadata={(event) => {
              const audio = event.currentTarget;
              audio.currentTime = Math.min(initialOffset.current, audio.duration);
            }}
            onTimeUpdate={(event) => onOffset(event.currentTarget.currentTime)}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onError={() => setError("Không đọc được bản ghi. Tải lại audio để thử tiếp.")}
            onEnded={() => void finish()}
          />}
          {ended
            ? <button type="button" className={secondaryButton} disabled={disabled || finishing} onClick={() => void finish()}>
                {finishing ? "Đang xác nhận…" : "Xác nhận đã nghe"}
              </button>
            : <button type="button"
                className={secondaryButton}
                disabled={disabled || playing || (!url && !error)}
                onClick={() => {
                  if (!url || error) { setUrl(""); setError(""); setReload((value) => value + 1); }
                  else void play();
                }}>
                {playing ? "Đang phát…" : error ? "Tải lại audio" : !url ? "Đang tải audio…" : startOffset > 0 ? "Tiếp tục phát" : "Phát audio"}
              </button>}
        </>
      )}
      {error && <p role="alert" className="w-full text-sm text-status-rejected-text">{error}</p>}
    </div>
  );
}
