"use client";

import { useEffect, useState } from "react";

type AudioState = { status: "loading" | "error" | "blocked" | "failed" } | { status: "ready"; url: string };

export function ListeningAudio({ exerciseId }: { exerciseId: string }) {
  const [state, setState] = useState<AudioState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    let poll: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      try {
        const response = await fetch(`/api/backend/exercises/${exerciseId}/audio`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (response.status === 202) {
          poll = setTimeout(load, 2_000);
          return;
        }
        if (response.status === 409) {
          setState({ status: "blocked" });
          return;
        }
        if (response.status === 503) {
          const detail = await response.json();
          if (controller.signal.aborted) return;
          if (detail.error === "audio_generation_failed") {
            setState({ status: "failed" });
            return;
          }
        }
        if (!response.ok || !response.headers.get("content-type")?.startsWith("audio/")) {
          throw new Error("Audio unavailable");
        }
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setState({ status: "ready", url });
      } catch {
        if (!controller.signal.aborted) setState({ status: "error" });
      }
    }

    void load();
    return () => {
      controller.abort();
      clearTimeout(poll);
      if (url) URL.revokeObjectURL(url);
    };
  }, [exerciseId, attempt]);

  return (
    <section aria-label="Audio Listening" className="rounded-xl border p-4">
      {state.status === "loading" && <p role="status">Đang chuẩn bị audio Listening…</p>}
      {state.status === "blocked" && <p role="status">Audio chưa đạt kiểm chứng.</p>}
      {state.status === "failed" && <p role="status">Tạo audio thất bại sau nhiều lần thử.</p>}
      {state.status === "error" && (
        <div className="flex flex-wrap items-center gap-3">
          <p role="status">Chưa thể tải audio Listening.</p>
          <button type="button" className="underline" onClick={() => {
            setState({ status: "loading" });
            setAttempt((current) => current + 1);
          }}>
            Thử lại
          </button>
        </div>
      )}
      {state.status === "ready" && <audio aria-label="Audio Listening" className="w-full" controls src={state.url} />}
    </section>
  );
}
