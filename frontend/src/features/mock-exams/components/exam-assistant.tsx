"use client";

import { useState } from "react";
import { SparkleIcon } from "@/components/icons";
import { callExamAssistant, type ExamCredentials } from "@/features/mock-exams/api";
import { errorMessage, secondaryButton } from "@/features/mock-exams/shared";

export function ExamAssistant({ credentials }: { credentials: ExamCredentials }) {
  const [message, setMessage] = useState("");
  const [history, setHistory] = useState<{ message: string; reply: string }[]>([]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  async function send() {
    const input = message.trim();
    if (!input) return;
    setSending(true);
    setError("");
    try {
      const { reply } = await callExamAssistant(credentials, input);
      setHistory((items) => [...items, { message: input, reply }]);
      setMessage("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSending(false);
    }
  }

  return (
    <details className="glass-card rounded-[20px] p-4">
      <summary className="cursor-pointer text-sm font-semibold">
        <span className="ml-1 inline-flex items-center gap-2"><SparkleIcon size={17} /> Trợ lý thi thử</span>
      </summary>
      <div className="mt-4 space-y-3">
        <div aria-live="polite" className="max-h-60 space-y-3 overflow-auto">
          {history.map(({ message, reply }, index) => (
            <div key={index} className="space-y-2 text-sm">
              <p className="rounded-xl bg-navy/10 px-3 py-2">{message}</p>
              <p className="whitespace-pre-wrap rounded-xl border border-white bg-white/70 px-3 py-2">{reply}</p>
            </div>
          ))}
        </div>
        {error && <p role="alert" className="text-sm text-status-rejected-text">{error}</p>}
        <form className="flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); void send(); }}>
          <input aria-label="Câu hỏi cho trợ lý" maxLength={500} value={message} disabled={sending}
            onChange={(event) => setMessage(event.target.value)} placeholder="Hỏi về thời gian hoặc quy chế"
            className="min-h-11 min-w-[12rem] flex-1 rounded-xl border border-navy/20 bg-white px-3 text-sm" />
          <button type="submit" disabled={sending || !message.trim()} className={secondaryButton}>{sending ? "Đang gửi…" : "Gửi"}</button>
        </form>
      </div>
    </details>
  );
}
