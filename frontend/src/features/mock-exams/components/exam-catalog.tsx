"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ChevronRightIcon } from "@/components/icons";
import {
  createMockSession, getCredentials, getMockSession, listMockExams, saveCredentials,
  type Exam, type ExamSession,
} from "@/features/mock-exams/api";
import { allSkills, errorMessage, panel, primaryButton, secondaryButton, sectionLabel, skills } from "@/features/mock-exams/shared";

type CatalogEntry = { exam: Exam; session: ExamSession | null };

export function ExamCatalog() {
  const router = useRouter();
  const [entries, setEntries] = useState<CatalogEntry[]>();
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const [opening, setOpening] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void listMockExams(controller.signal).then(async ({ exams }) => {
      const items = await Promise.all(exams.filter((exam) => exam.lrw_ready && exam.speaking_ready).map(async (exam) => {
        const credentials = getCredentials(exam.id);
        const session = credentials ? await getMockSession(credentials, controller.signal).catch(() => null) : null;
        return { exam, session };
      }));
      if (!controller.signal.aborted) setEntries(items);
    }).catch((err: unknown) => {
      if (!controller.signal.aborted) setError(errorMessage(err));
    });
    return () => controller.abort();
  }, [reload]);

  async function open(exam: Exam) {
    setOpening(exam.id);
    setError("");
    try {
      let credentials = getCredentials(exam.id);
      if (!credentials) {
        const session = await createMockSession(exam.id);
        credentials = { id: session.id, token: session.session_token };
        saveCredentials(exam.id, credentials);
      }
      router.push(`/mock/thi/${credentials.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setOpening("");
    }
  }

  return (
    <main className="flex flex-col gap-5">
      <header className={`${panel} flex flex-wrap items-center justify-between gap-5`}>
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight sm:text-[38px]">Thi thử IELTS</h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">Thi Nghe → Đọc → Viết → Nói trong cùng một lượt.</p>
        </div>
        <div className="flex gap-2" aria-hidden="true">
          {allSkills.map((skill) => {
            const { Icon } = skills[skill];
            return <span key={skill} className="grid size-11 place-items-center rounded-2xl border border-white/80 bg-white/60 text-navy"><Icon size={20} /></span>;
          })}
        </div>
      </header>

      {error && <div role="alert" className={`${panel} flex flex-wrap items-center justify-between gap-3 text-sm text-status-rejected-text`}>
        <p>{error}</p>
        <button type="button" className={secondaryButton} onClick={() => { setError(""); setReload((value) => value + 1); }}>Thử lại</button>
      </div>}
      {!entries && !error && <p className={`${panel} text-sm text-muted`} role="status">Đang tải đề thi thử…</p>}
      {entries?.length === 0 && <p className={`${panel} text-sm text-muted`}>Chưa có bộ đề thi thử sẵn sàng.</p>}
      {entries?.map(({ exam, session }) => (
        <article key={exam.id} className={panel}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-extrabold tracking-tight">{exam.title}</h2>
            {typeof session?.overall_band === "number" && <p className="rounded-full bg-navy px-4 py-2 text-sm font-semibold text-cream">Overall {session.overall_band.toFixed(1)}</p>}
          </div>
          <div className="mt-4 flex flex-col gap-4">
            <ul className="grid gap-2 text-sm sm:grid-cols-2">
              {allSkills.map((skill) => {
                const { label, description, Icon } = skills[skill];
                return <li key={skill} className="glass-card flex items-center gap-2 rounded-[16px] p-3">
                  <Icon size={17} className="shrink-0 text-navy" />
                  <span className="font-semibold">{label}</span>
                  <span className="text-muted">{session ? sectionLabel(session, skill) : description}</span>
                </li>;
              })}
            </ul>
            <button type="button" className={`${primaryButton} self-start`} disabled={!!opening} onClick={() => void open(exam)}>
              {opening === exam.id ? "Đang mở…" : session && allSkills.every((skill) => session.sections[skill].status === "submitted")
                ? "Xem kết quả" : session?.current_skill ? "Tiếp tục thi" : "Mở bộ đề"}
              <ChevronRightIcon size={16} />
            </button>
          </div>
        </article>
      ))}
    </main>
  );
}
