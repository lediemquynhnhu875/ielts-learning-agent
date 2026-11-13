"use client";

import { useEffect, useRef, useState } from "react";
import { MicIcon } from "@/components/icons";
import { pillClass } from "@/components/ui";
import { validateSpeakingAudio } from "@/lib/api/speaking";

/** Own microphone tracks, recording and object URLs for one question only. */
export function SpeakingAudio({ disabled, maxSeconds, onFile, onRecording }: {
  disabled: boolean; maxSeconds: number; onFile: (file: File | null) => void; onRecording: (active: boolean) => void;
}) {
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const mounted = useRef(true);
  const locked = useRef(false);
  const [recording, setRecording] = useState(false);
  const [checking, setChecking] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (recorder.current?.state === "recording") recorder.current.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    if (!file) return;
    const next = URL.createObjectURL(file);
    setUrl(next); // eslint-disable-line react-hooks/set-state-in-effect -- browser-only object URL
    return () => URL.revokeObjectURL(next);
  }, [file]);

  useEffect(() => {
    if (!recording) return;
    const started = Date.now();
    const timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - started) / 1000);
      setSeconds(elapsed);
      if (elapsed >= maxSeconds && recorder.current?.state === "recording") recorder.current.stop();
    }, 250);
    return () => clearInterval(timer);
  }, [recording, maxSeconds]);

  function choose(next: File) {
    const problem = validateSpeakingAudio(next);
    setError(problem ?? "");
    if (problem) return;
    setFile(next);
    onFile(next);
  }

  async function start() {
    if (locked.current) return;
    locked.current = true;
    setChecking(true);
    setError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") throw new Error("Trình duyệt chưa hỗ trợ ghi âm. Bạn có thể chọn file audio.");
      const audio = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) { audio.getTracks().forEach((track) => track.stop()); return; }
      stream.current = audio;
      const mimeType = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find((type) => MediaRecorder.isTypeSupported(type));
      const instance = new MediaRecorder(audio, mimeType ? { mimeType } : undefined);
      recorder.current = instance;
      const chunks: Blob[] = [];
      instance.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      instance.onstop = () => {
        audio.getTracks().forEach((track) => track.stop());
        locked.current = false;
        if (!mounted.current) return;
        setRecording(false);
        onRecording(false);
        const type = instance.mimeType || mimeType || "audio/webm";
        const extension = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
        choose(new File(chunks, `answer.${extension}`, { type }));
      };
      instance.start();
      setSeconds(0);
      setFile(null);
      setUrl("");
      onFile(null);
      setRecording(true);
      onRecording(true);
    } catch (error) {
      stream.current?.getTracks().forEach((track) => track.stop());
      locked.current = false;
      if (mounted.current) setError(error instanceof DOMException ? "Chưa truy cập được micro. Kiểm tra quyền trình duyệt hoặc chọn file audio." : error instanceof Error ? error.message : "Không ghi âm được.");
    } finally {
      if (mounted.current) setChecking(false);
    }
  }

  return <div className="flex flex-col gap-3">
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" className={pillClass(recording ? "orange" : "navy")} disabled={disabled || checking} onClick={() => recording ? recorder.current?.stop() : void start()}>
        <MicIcon size={18} />{recording ? "Dừng ghi âm" : checking ? "Đang mở micro…" : "Ghi âm câu trả lời"}
      </button>
      {recording && <span role="status" className="text-sm font-semibold tabular-nums">Đang ghi {seconds}s / {maxSeconds}s</span>}
    </div>
    <label className="text-sm font-semibold">Hoặc chọn file audio
      <input type="file" accept=".wav,.m4a,.mp4,.webm,.mp3,.ogg,.flac" disabled={disabled || recording || checking} className="mt-2 block w-full text-sm file:mr-3 file:rounded-full file:border-0 file:bg-white/80 file:px-4 file:py-2" onChange={(event) => { const next = event.target.files?.[0]; if (next) choose(next); event.target.value = ""; }} />
    </label>
    <p className="text-xs text-muted">Tối đa 24 MB. Bản ghi chỉ được gửi khi bạn bấm gửi câu trả lời.</p>
    {file && <div className="rounded-2xl bg-white/60 p-3"><p className="mb-2 truncate text-xs text-muted">{file.name}</p><audio controls src={url} className="h-10 w-full" /></div>}
    {error && <p role="alert" className="text-sm text-status-rejected-text">{error}</p>}
  </div>;
}
