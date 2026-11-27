"use client";

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

type StudyView = "plan" | "approval" | "memory" | "srs" | "review" | "sentence" | "add" | "library";
type Weakness = { id: string; key?: string; weakness_key?: string; weakness: string; skill: string; count: number; mastery: number; status: string; first_seen: string; last_seen: string };
type PlanItem = { week: number; day: number; skill: string; activity: string; duration_min: number; weaknesses?: { key: string; weakness: string; count: number }[]; targets?: { entry_id: string }[] };
type Plan = { id: string; version: number; status: string; generated_at: string; rationale: string; items: PlanItem[] };
type Card = { id: string; word: string; meaning: string; collocation: string; example: string; due_date: string; interval_days: number; repetitions: number; ease: number };
type Attempt = { id: string; title: string; skill: string; text: string; errors: { key: string; quote: string; description: string }[] };
type Observation = { key: string; description: string; count: number; attempt_count: number };
type DashboardData = { observations: Observation[]; goal: { target_band: number; exam_date: string; hours_per_week: number }; plans: Plan[]; memory: Weakness[]; evidence: { entry_id: string; attempt_id: string; quote_or_item_id: string }[]; cards: Card[]; reviews: { card_id: string; quality: number; date: string; interval_days: number; ease: number }[]; attempts: Attempt[]; context: { source_count: number; kept_count: number; estimated_tokens: number; kept_ids: string[] }; stats: { total: number; due_today: number; due_next_7_days: number; mature: number; new: number } };
type FillResult = { card_id: string; word: string; answer: string | null; outcome: "correct" | "typo" | "incorrect" | "skipped"; recorded: boolean };
type Turn = { thread_id: string; plan_id?: string; status: string; plan?: { rationale: string; items: PlanItem[] }; question?: string; progress?: { current: number; total: number }; mode?: string; choices?: string[]; flashcard?: { word: string; meaning: string; collocation: string; example: string }; feedback?: { quality: number; feedback: string; next_due?: string; interval_days?: number; recorded?: boolean; card_id?: string }; summary?: { reviewed: number; correct: number; incorrect: number; average_quality: number | null; difficult: { word: string }[]; fill_results?: FillResult[] } };
type Suggestion = { word: string; meaning: string; collocation: string; example: string; estimated_level?: string };
type Learner = { learner_id: string; display_name: string; email: string; external_ref: string | null; attempt_count: number; memory_count: number; target_band: number | null };
const weaknessLabels: Record<string, string> = {
  "WRT.GRA.ARTICLE": "Dùng mạo từ (a, an, the)",
  "WRT.GRA.TENSE": "Sử dụng thì của động từ",
  "WRT.LEX.WORD_FORM": "Dùng sai dạng từ",
  "WRT.GRA.WORD_ORDER": "Sắp xếp trật tự từ",
  "WRT.GRA.PLURAL": "Danh từ số ít và số nhiều",
  "WRT.GRA.PREPOSITION": "Dùng giới từ",
  "WRT.GRA.AGREEMENT": "Hòa hợp chủ ngữ và động từ",
  "WRT.LEX.SPELLING": "Chính tả",
};

function weaknessLabel(key: string | undefined, description: string): string {
  if (description.startsWith("Synthetic IELTS annotation:")) {
    return weaknessLabels[key ?? ""] ?? `Lỗi ${key ?? "chưa phân loại"}`;
  }
  return description.split(". Evidence from")[0];
}

let activeLearnerId = "";

const views: { id: StudyView; label: string; icon: string }[] = [
  { id: "plan", label: "Kế hoạch tuần", icon: "▦" }, { id: "approval", label: "Duyệt đề xuất", icon: "✓" },
  { id: "memory", label: "Bộ nhớ điểm yếu", icon: "◉" }, { id: "srs", label: "Dashboard ôn tập", icon: "◷" },
  { id: "review", label: "Ôn thẻ", icon: "▤" }, { id: "sentence", label: "Luyện đặt câu", icon: "✎" },
  { id: "add", label: "Thêm thẻ", icon: "+" }, { id: "library", label: "Thư viện thẻ", icon: "▧" },
];

async function api<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(`/api/study/${path}`, {
    method: body === undefined ? "GET" : "POST",
    ...(body === undefined ? {} : { headers: { "content-type": "application/json" }, body: JSON.stringify({ learner_id: activeLearnerId, ...body }) }),
  });
  const result = await response.json();
  if (response.status === 401) { window.location.assign("/login"); throw new Error("unauthorized"); }
  if (!response.ok || result.status === "error") throw new Error(result.message || result.error || "StudyFlow request failed.");
  return result as T;
}

const dateLabel = (value?: string) => value ? new Date(`${value.slice(0, 10)}T00:00:00`).toLocaleDateString("vi-VN") : "—";
const stateOfCard = (card: Card) => card.repetitions === 0 ? "mới" : card.interval_days >= 21 ? "thuộc" : "đang học";

function FillResults({ results }: { results: FillResult[] }) {
  const labels = { correct: "Đúng", typo: "Sai chính tả nhẹ", incorrect: "Sai", skipped: "Bỏ qua" };
  return <section className="mt-4 rounded-2xl bg-white/65 p-4" aria-label="Kết quả điền từ">
    <h2 className="font-bold">Kết quả từng từ</h2>
    <p className="mt-1 text-sm text-muted">{(Object.keys(labels) as FillResult["outcome"][]).map((key) => `${labels[key]}: ${results.filter((item) => item.outcome === key).length}`).join(" · ")}</p>
    <ul className="mt-3 space-y-2">{results.map((item) => <li key={item.card_id} className="rounded-xl bg-white p-3 text-sm">
      <div className="flex flex-wrap justify-between gap-2"><strong>{item.word}</strong><span className="font-semibold">{labels[item.outcome]}</span></div>
      <p className="mt-1 text-muted">Bạn nhập: {item.outcome === "skipped" ? "Bỏ qua" : item.answer ?? "Không có dữ liệu"}</p>
      {!item.recorded && <p className="mt-1 text-status-rejected-text">Chưa lưu được lượt ôn</p>}
    </li>)}</ul>
  </section>;
}

export function StudyDashboard() {
  const [view, setView] = useState<StudyView>("plan");
  const [data, setData] = useState<DashboardData | null>(null);
  const [learner, setLearner] = useState<Learner | null>(null);
  const [learnerId, setLearnerId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [week, setWeek] = useState(1);
  const [proposal, setProposal] = useState<Turn | null>(null);
  const [review, setReview] = useState<Turn | null>(null);
  const [sessionsLoaded, setSessionsLoaded] = useState(false);
  const [reason, setReason] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const [revealed, setRevealed] = useState(false);
  const [recallAnswer, setRecallAnswer] = useState("");
  const [attemptId, setAttemptId] = useState("");
  const [memoryAttemptId, setMemoryAttemptId] = useState("");
  const [memoryErrorKey, setMemoryErrorKey] = useState("");
  const [level, setLevel] = useState("B2");
  const [selectedText, setSelectedText] = useState("");
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [toast, setToast] = useState("");
  const [sentenceResult, setSentenceResult] = useState<{ quality: number; feedback: string } | null>(null);

  const refresh = useCallback(async () => { if (learnerId) setData(await api<DashboardData>(`dashboard?learner_id=${encodeURIComponent(learnerId)}`)); }, [learnerId]);
  useEffect(() => {
    void api<{ user: Learner }>("me").then(({ user }) => {
      setLearner(user);
      activeLearnerId = user.learner_id;
      setLearnerId(user.learner_id);
    }).catch((cause: unknown) => {
      if (cause instanceof Error && /unauthorized/i.test(cause.message)) window.location.assign("/login");
      else setError(cause instanceof Error ? cause.message : "Cannot load learner session.");
    });
  }, []);
  useEffect(() => {
    activeLearnerId = learnerId;
    if (!learnerId) return;
    let active = true;
    const timer = window.setTimeout(() => {
      const saved = sessionStorage.getItem(`studyflow-sessions:${learnerId}`);
      if (saved) {
        try {
          const state = JSON.parse(saved) as { proposal?: Turn | null; review?: Turn | null };
          if (active) {
            setProposal(state.proposal ?? null);
            setReview(state.review ?? null);
          }
        } catch {
          if (active) {
            setProposal(null);
            setReview(null);
          }
        }
      } else if (active) {
        setProposal(null);
        setReview(null);
      }
      if (active) setSessionsLoaded(true);
    }, 0);
    const refreshTimer = window.setTimeout(() => {
      void refresh().catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Cannot load data."));
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timer);
      window.clearTimeout(refreshTimer);
    };
  }, [learnerId, refresh]);
  useEffect(() => {
    if (!sessionsLoaded) return;
    try { sessionStorage.setItem(`studyflow-sessions:${learnerId}`, JSON.stringify({ proposal, review })); } catch { /* storage có thể tắt */ }
  }, [proposal, review, sessionsLoaded, learnerId]);
  useEffect(() => { if (!toast) return; const timer = window.setTimeout(() => setToast(""), 3200); return () => window.clearTimeout(timer); }, [toast]);

  const run = async (action: () => Promise<void>) => {
    if (loading) return;
    setLoading(true); setError(""); setNotice("");
    try { await action(); await refresh(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Không thể hoàn thành thao tác."); }
    finally { setLoading(false); }
  };
  const activePlan = data?.plans.find((plan) => plan.status === "active");
  const pendingPlan = data?.plans.find((plan) => plan.status === "proposed");
  const weeks = Math.max(1, ...(activePlan?.items ?? []).map((item) => item.week));
  const currentItems = (activePlan?.items ?? []).filter((item) => item.week === week);
  const dueCards = (data?.cards ?? []).filter((card) => card.due_date <= new Date().toISOString().slice(0, 10));
  const filteredCards = useMemo(() => (data?.cards ?? []).filter((card) => card.word.toLowerCase().includes(search.toLowerCase()) && (!filter || stateOfCard(card) === filter)), [data, filter, search]);

  if (!data && !error) return <section className="glass rounded-[32px] p-8 text-muted">Đang tải StudyFlow…</section>;

  const makePlan = () => run(async () => {
    const turn = await api<Turn>("uc05/start", {}); setProposal(turn); setView("approval");
  });
  const decide = (accept: boolean) => run(async () => {
    if (!proposal) return;
    if (!accept && !reason.trim()) throw new Error("Vui lòng nhập lý do từ chối.");
    await api("uc05/decide", { thread_id: proposal.thread_id, accept, reason: accept ? "" : reason.trim() });
    setProposal(null); setReason(""); setNotice(accept ? "Đã áp dụng kế hoạch mới." : "Đã từ chối đề xuất. Kế hoạch đang áp dụng được giữ nguyên."); setView("plan");
  });
  const startReview = (selectedMode: "flashcard" | "multiple_choice" | "recall" | "fill_word") => run(async () => {
    const turn = await api<Turn>("uc06/start", { mode: selectedMode }); setReview(turn); setRevealed(false); setRecallAnswer("");
    if (turn.status === "awaiting_answer") setView("review"); else setNotice("Hôm nay chưa có thẻ đến hạn.");
  });
  const answerReview = (answer: string) => run(async () => {
    if (!review) return;
    const turn = await api<Turn>("uc06/answer", { thread_id: review.thread_id, answer }); setReview(turn); setRevealed(false); setRecallAnswer("");
  });

  const panel = (title: string, subtitle?: string, action?: ReactNode) => <div className="mb-5 flex flex-wrap items-start justify-between gap-4"><div><h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>{subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}</div>{action}</div>;
  const cardClass = "glass-card rounded-[24px] p-5";
  const activity = (item: PlanItem) => <div key={`${item.week}-${item.day}-${item.activity}`} className="glass-card mb-2 rounded-2xl border-l-4 border-l-sky p-3 text-sm"><b>{item.skill}</b><span className="text-muted"> · {item.duration_min} phút</span><p className="mt-1">{item.activity}</p>{item.weaknesses?.map((weakness) => <p key={weakness.key} className="mt-1 text-xs text-muted">• {weakness.weakness} ({weakness.count} lần)</p>)}</div>;

  return <div className="min-w-0">
    <section className="glass mb-5 rounded-[32px] p-5 md:p-7">
      <div className="flex flex-wrap items-center justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-[.18em] text-muted">Không gian học tập</p><h1 className="mt-1 text-3xl font-extrabold">StudyFlow</h1><p className="mt-1 text-sm text-muted">Kế hoạch cá nhân và ôn từ vựng SRS</p></div><div className="flex flex-wrap items-center gap-2"><span className="rounded-full bg-status-correct/15 px-3 py-2 text-xs font-semibold">PostgreSQL | {learner?.external_ref} | {learner?.display_name}</span><button disabled={loading} onClick={() => void api("auth/logout", {}).then(() => window.location.assign("/login"))} className="rounded-full bg-white/70 px-3 py-2 text-xs font-bold">Sign out</button><span className="rounded-full bg-sky/20 px-3 py-2 text-xs font-semibold">UC-05 · UC-06</span>{(proposal?.status === "awaiting_decision" || review?.status === "awaiting_answer") && <button disabled={loading} onClick={() => void run(async () => { const kind = proposal?.status === "awaiting_decision" ? "uc05" : "uc06"; const current = kind === "uc05" ? proposal : review; const turn = await api<Turn>("restart", { kind, thread_id: current?.thread_id }); if (kind === "uc05") setProposal(turn); else setReview(turn); setNotice("Đã tải lại phiên từ checkpoint."); })} className="rounded-full bg-white/70 px-4 py-2 text-xs font-bold text-navy disabled:opacity-50">Tiếp tục phiên</button>}</div></div>
      <nav aria-label="StudyFlow" className="mt-5 flex gap-2 overflow-x-auto pb-1">{views.map((item) => <button key={item.id} onClick={() => setView(item.id)} className={`shrink-0 rounded-full px-3.5 py-2 text-sm font-semibold transition ${view === item.id ? "bg-navy text-cream shadow-md" : "bg-white/65 text-navy hover:bg-white"}`}><span className="mr-2">{item.icon}</span>{item.label}</button>)}</nav>
    </section>
    {(error || notice) && <div role={error ? "alert" : "status"} className={`mb-4 rounded-2xl px-4 py-3 text-sm ${error ? "bg-status-rejected/10 text-status-rejected-text" : "bg-status-correct/10 text-status-correct-text"}`}>{error || notice}{error && <button className="ml-3 font-bold underline" onClick={() => void refresh().catch(() => {})}>Thử tải lại</button>}</div>}
    {loading && <div className="mb-3 h-1 overflow-hidden rounded-full bg-white/60"><div className="h-full w-1/3 animate-slide-bar bg-orange" /></div>}

    {view === "plan" && data && <>
      <section className={`${cardClass} mb-5`}>
        {panel("Kế hoạch tuần", `Mục tiêu band ${data.goal.target_band} · ${data.goal.hours_per_week} giờ mỗi tuần · Kỳ thi ${dateLabel(data.goal.exam_date)}`, <button disabled={loading} onClick={makePlan} className="rounded-full bg-orange px-5 py-3 font-bold text-navy-deep disabled:opacity-50">＋ Tạo đề xuất</button>)}
        <form className="mb-4 flex flex-wrap items-end gap-2 rounded-2xl bg-white/45 p-3" onSubmit={(event) => { event.preventDefault(); const form = new FormData(event.currentTarget); void run(async () => { await api("goal/update", { target_band: Number(form.get("target_band")), exam_date: String(form.get("exam_date")), hours_per_week: Number(form.get("hours_per_week")) }); setNotice("Đã cập nhật mục tiêu trong PostgreSQL."); }); }}><label className="text-xs">Band mục tiêu<input name="target_band" type="number" step="0.5" min="1" max="9" defaultValue={data.goal.target_band} className="mt-1 block w-28 rounded-xl bg-white p-2" /></label><label className="text-xs">Ngày thi<input name="exam_date" type="date" defaultValue={data.goal.exam_date.slice(0, 10)} className="mt-1 block rounded-xl bg-white p-2" /></label><label className="text-xs">Giờ / tuần<input name="hours_per_week" type="number" min="1" max="60" defaultValue={data.goal.hours_per_week} className="mt-1 block w-28 rounded-xl bg-white p-2" /></label><button disabled={loading} className="rounded-full bg-sky/30 px-4 py-2 text-sm font-bold disabled:opacity-50">Cập nhật mục tiêu</button><span className="text-xs text-muted">Dùng cho eval: ngày thi còn 2 tuần, 3 giờ/tuần.</span></form>
        <div className="mb-4 flex flex-wrap gap-2">{Array.from({ length: weeks }, (_, i) => i + 1).map((n) => <button key={n} onClick={() => setWeek(n)} className={`rounded-full px-4 py-2 text-sm font-bold ${week === n ? "bg-navy text-cream" : "bg-white/70 text-navy"}`}>Tuần {n}</button>)}</div>
        {activePlan ? <><p className="mb-3 text-sm font-bold">{(currentItems.reduce((sum, item) => sum + item.duration_min, 0) / 60).toFixed(1)} / {data.goal.hours_per_week} giờ đã lên lịch</p><div className="grid grid-cols-1 gap-3 overflow-x-auto md:grid-cols-2 xl:grid-cols-4">{["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((day, index) => <div key={day} className="min-h-28 rounded-2xl bg-white/45 p-3"><b className="mb-2 block text-xs text-muted">{day}</b>{currentItems.filter((item) => item.day === index + 1).map(activity)}{!currentItems.some((item) => item.day === index + 1) && <span className="text-sm text-muted">—</span>}</div>)}</div></> : <p className="text-sm text-muted">Chưa có kế hoạch đang áp dụng. Tạo đề xuất để bắt đầu.</p>}
      </section>
      <section className={`${cardClass} mb-5`}><h2 className="mb-3 text-lg font-bold">Điểm yếu cần cải thiện</h2><div className="grid gap-3 md:grid-cols-2">{data.memory.map((entry) => <details key={entry.id} className="rounded-2xl bg-white/55 p-4"><summary className="cursor-pointer font-semibold">{weaknessLabel(entry.weakness_key ?? entry.key, entry.weakness)}</summary><p className="mt-2 text-sm text-muted">{entry.skill} · Gặp {entry.count} lần · {entry.status}{data.context.kept_ids.includes(entry.id) ? " · Được đưa vào ngữ cảnh" : ""}</p>{data.evidence.filter((e) => e.entry_id === entry.id).map((e) => <p key={`${e.attempt_id}-${e.quote_or_item_id}`} className="mt-2 text-xs">{e.attempt_id} · {e.quote_or_item_id}</p>)}</details>)}{data.memory.length === 0 && data.attempts.length === 0 ? <div className="rounded-2xl bg-white/55 p-4 md:col-span-2"><b>Chưa có lịch sử học.</b><p className="mt-1 text-sm text-muted">Kế hoạch khởi đầu chia thời gian cân bằng cho 4 kỹ năng và có bài chẩn đoán ngắn. Sau các buổi học đầu tiên, Study Planner sẽ cá nhân hóa theo kết quả thật.</p><button onClick={() => setView("plan")} className="mt-3 rounded-full bg-navy px-4 py-2 text-sm font-bold text-cream">Mở kế hoạch học</button></div> : data.memory.length === 0 && <div className="rounded-2xl bg-white/55 p-4 md:col-span-2"><b>Chưa có memory được xác nhận.</b><p className="mt-1 text-sm text-muted">Dữ liệu học có {data.observations.reduce((sum, item) => sum + item.count, 0)} ghi nhận lỗi từ {data.attempts.length} bài. Mở tab Memory để lỗi có bằng chứng thành memory.</p><p className="mt-3 text-sm font-semibold">Các lỗi gặp nhiều nhất</p><ol className="mt-2 space-y-3">{[...data.observations].sort((a, b) => b.count - a.count || a.key.localeCompare(b.key)).slice(0, 5).map((item, index, items) => <li key={item.key} className="text-sm"><div className="flex flex-wrap justify-between gap-x-3"><span><b>{index + 1}. {weaknessLabel(item.key, item.description)}</b>{item.count === items[0].count && " · Nhiều nhất"}</span><span>{item.count} lần · {item.attempt_count} bài</span></div><div className="mt-1 h-2 rounded-full bg-white"><div className="h-full rounded-full bg-orange" style={{ width: `${item.count / items[0].count * 100}%` }} /></div></li>)}</ol><p className="mt-2 text-xs text-muted">Thanh thể hiện số lần so với lỗi xuất hiện nhiều nhất; các loại lỗi có thể cùng có số lần cao nhất.</p></div>}</div></section>
      <section className={`${cardClass} mb-5`}><h2 className="mb-3 text-lg font-bold">Memory · State · Context</h2><div className="grid gap-3 md:grid-cols-3"><Metric title="Memory dài hạn" value={`${data.memory.length}`} note="điểm yếu được lưu" /><Metric title="Phiên duyệt" value={proposal?.status === "awaiting_decision" ? "Chờ duyệt" : pendingPlan ? "Có đề xuất" : "Sẵn sàng"} note="checkpoint hỗ trợ tiếp tục phiên" /><Metric title="Context model" value={`${data.context.kept_count}/${data.context.source_count}`} note={`khoảng ${data.context.estimated_tokens} token`} /></div></section>
      <section className={cardClass}><h2 className="mb-3 text-lg font-bold">Lịch sử phiên bản</h2>{[...data.plans].sort((a, b) => b.version - a.version).map((plan) => <div key={plan.id} className="flex flex-wrap items-center gap-3 border-b border-white/60 py-3 text-sm"><b>Phiên bản {plan.version}</b><span className="rounded-full bg-sky/20 px-2.5 py-1">{plan.status}</span><span className="text-muted">{dateLabel(plan.generated_at)}</span></div>)}</section>
    </>}

    {view === "approval" && data && <section className={cardClass}>{panel("Duyệt đề xuất", "Kế hoạch cũ chỉ thay đổi sau khi bạn đồng ý.")}{proposal?.status === "awaiting_decision" && proposal.plan ? <><p className="mb-4 rounded-2xl bg-orange/15 p-4 text-sm">{proposal.plan.rationale}</p><div className="grid gap-4 lg:grid-cols-2"><div className="rounded-2xl bg-white/45 p-4"><h2 className="mb-3 font-bold">Kế hoạch hiện tại</h2>{activePlan?.items.map(activity) ?? <p className="text-sm text-muted">Chưa có kế hoạch.</p>}</div><div className="rounded-2xl bg-white/45 p-4"><h2 className="mb-3 font-bold">Đề xuất mới</h2>{proposal.plan.items.map(activity)}</div></div><div className="mt-4 flex flex-wrap gap-2"><button disabled={loading} onClick={() => decide(true)} className="rounded-full bg-navy px-5 py-3 font-bold text-cream disabled:opacity-50">Duyệt kế hoạch</button><button onClick={() => document.getElementById("study-reject")?.classList.toggle("hidden")} className="rounded-full bg-status-rejected/10 px-5 py-3 font-bold text-status-rejected-text">Từ chối</button></div><div id="study-reject" className="mt-3 hidden"><label className="mb-2 block text-sm font-semibold" htmlFor="reject-reason">Lý do từ chối (bắt buộc)</label><textarea id="reject-reason" value={reason} onChange={(e) => setReason(e.target.value)} className="w-full rounded-2xl border border-white bg-white/70 p-3" rows={3} /><button disabled={loading} onClick={() => decide(false)} className="mt-2 rounded-full bg-status-rejected px-5 py-3 font-bold text-white">Xác nhận từ chối</button></div></> : <p className="text-sm text-muted">Chưa có đề xuất đang chờ. Hãy tạo đề xuất từ màn Kế hoạch tuần.</p>}</section>}

    {view === "memory" && data && <section className={cardClass}>{panel("Bộ nhớ điểm yếu", "Các điểm yếu này được dùng để ưu tiên nội dung trong kế hoạch học.")}<div className="overflow-x-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead className="text-xs uppercase text-muted"><tr><th className="p-3">Điểm yếu</th><th className="p-3">Kỹ năng</th><th className="p-3">Số lần</th><th className="p-3">Trạng thái</th><th className="p-3"></th></tr></thead><tbody>{data.memory.map((entry) => <tr key={entry.id} className="border-t border-white/60"><td className="p-3"><b>{weaknessLabel(entry.weakness_key ?? entry.key, entry.weakness)}</b><details className="mt-1"><summary className="cursor-pointer text-xs text-muted">Xem dẫn chứng</summary>{data.evidence.filter((e) => e.entry_id === entry.id).map((e) => <p key={e.quote_or_item_id} className="mt-1 text-xs">{e.attempt_id} · {e.quote_or_item_id}</p>)}</details></td><td className="p-3">{entry.skill}</td><td className="p-3">{entry.count}</td><td className="p-3">{entry.status}</td><td className="p-3"><button onClick={() => { const text = window.prompt("Chỉnh sửa mô tả điểm yếu", entry.weakness); if (text?.trim()) void run(async () => { await api("memory/edit", { id: entry.id, weakness: text.trim() }); }); }} className="mr-2 font-semibold text-navy underline">Sửa</button><button onClick={() => { if (window.confirm("Xóa điểm yếu này khỏi bộ nhớ?")) void run(async () => { await api("memory/delete", { id: entry.id }); }); }} className="font-semibold text-status-rejected-text underline">Xóa</button></td></tr>)}</tbody></table></div><div className="mt-5 rounded-2xl bg-white/55 p-4"><h2 className="font-bold">Ghi nhận lỗi từ bài Writing PostgreSQL</h2><p className="my-2 text-sm text-muted">Choose a Writing attempt to record an evidenced error or a clean session.</p><div className="flex flex-wrap gap-2"><select value={memoryAttemptId} onChange={(event) => { setMemoryAttemptId(event.target.value); setMemoryErrorKey(""); }} className="max-w-full rounded-full border border-white bg-white px-4 py-2"><option value="">Chọn bài Writing</option>{data.attempts.filter((attempt) => attempt.skill.toLowerCase() === "writing").map((attempt) => <option key={attempt.id} value={attempt.id}>{attempt.title} | {attempt.id.slice(0, 8)}</option>)}</select>{(() => { const attempt = data.attempts.find((item) => item.id === memoryAttemptId); const errors = attempt?.errors ?? []; return <><select value={memoryErrorKey} onChange={(event) => setMemoryErrorKey(event.target.value)} className="rounded-full border border-white bg-white px-4 py-2"><option value="">Chọn lỗi có evidence</option>{errors.filter((item) => item.quote).map((item, index) => <option key={`${item.key}-${index}`} value={`${item.key}::${item.quote}`}>{weaknessLabel(item.key, item.description)}</option>)}</select><button disabled={loading || !memoryAttemptId || !memoryErrorKey} onClick={() => void run(async () => { const [weakness_key, quote] = memoryErrorKey.split("::"); await api("memory/observe", { attempt_id: memoryAttemptId, weakness_key, quote }); setNotice("Đã ghi nhận lỗi vào memory PostgreSQL."); })} className="rounded-full bg-navy px-4 py-2 font-bold text-cream disabled:opacity-50">Ghi nhận lỗi</button><button disabled={loading || !memoryAttemptId} onClick={() => void run(async () => { await api("memory/clean", { attempt_id: memoryAttemptId }); setNotice("Đã ghi nhận buổi sạch."); })} className="rounded-full bg-sky/30 px-4 py-2 font-bold disabled:opacity-50">Ghi nhận buổi sạch</button></>; })()}</div></div><p className="mt-4 text-xs text-muted">Dữ liệu demo. Bộ nhớ chỉ được bổ sung từ bằng chứng của bài làm đã xác thực.</p></section>}

    {view === "srs" && data && <><section className={`${cardClass} mb-5`}>{panel("Ôn tập từ vựng", "Một chút mỗi ngày, nhớ lâu hơn.", <button onClick={() => setView("review")} className="rounded-full bg-orange px-5 py-3 font-bold text-navy-deep">Chọn chế độ ôn</button>)}<div className="grid gap-3 md:grid-cols-3"><Metric title="Đến hạn hôm nay" value={`${data.stats.due_today}`} note="thẻ cần ôn" /><Metric title="Thư viện" value={`${data.stats.total}`} note={`${data.stats.new} mới · ${Math.max(0, data.stats.total - data.stats.new - data.stats.mature)} đang học · ${data.stats.mature} đã thuộc`} /><Metric title="Ôn 7 ngày tới" value={`${data.stats.due_next_7_days}`} note="thẻ đến hạn" /></div></section><section className={cardClass}><h2 className="mb-3 text-lg font-bold">Lịch ôn 7 ngày tới</h2><div className="flex h-44 items-end gap-3">{Array.from({ length: 7 }, (_, i) => { const day = new Date(); day.setDate(day.getDate() + i); const key = day.toISOString().slice(0, 10); const count = data.cards.filter((card) => card.due_date === key).length; return <div key={key} className="flex flex-1 flex-col items-center gap-2 text-xs text-muted"><b>{count}</b><div className="w-full max-w-10 rounded-t-lg bg-sky" style={{ height: `${Math.max(5, count * 16)}px` }} /><span>{day.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" })}</span></div>; })}</div></section></>}

    {view === "review" && <section className={cardClass}>{panel(review?.status === "awaiting_answer" ? "Ôn thẻ" : "Chọn cách ôn tập", "Ôn tối đa 10 thẻ đến hạn. Lượt ôn cập nhật lịch SRS.")} {!review || review.status === "complete" ? <><div className="grid gap-4 md:grid-cols-3"><div className="rounded-2xl bg-white/55 p-5"><h2 className="text-lg font-bold">Flashcard</h2><p className="my-2 text-sm text-muted">Lật thẻ, sau đó tự đánh giá mức độ ghi nhớ.</p><button disabled={loading || dueCards.length === 0} onClick={() => startReview("flashcard")} className="rounded-full bg-navy px-4 py-2.5 font-bold text-cream disabled:opacity-50">Ôn flashcard</button></div><div className="rounded-2xl bg-white/55 p-5"><h2 className="text-lg font-bold">Trắc nghiệm</h2><p className="my-2 text-sm text-muted">Chọn nghĩa đúng của từ trong các đáp án.</p><button disabled={loading || dueCards.length === 0} onClick={() => startReview("multiple_choice")} className="rounded-full bg-navy px-4 py-2.5 font-bold text-cream disabled:opacity-50">Ôn trắc nghiệm</button></div><div className="rounded-2xl bg-white/55 p-5"><h2 className="text-lg font-bold">Điền từ</h2><p className="my-2 text-sm text-muted">Xem nghĩa và nhập từ hoặc cụm từ tiếng Anh. Sai chính tả nhẹ sẽ được nhắc sửa.</p><button disabled={loading || dueCards.length === 0} onClick={() => startReview("fill_word")} className="rounded-full bg-navy px-4 py-2.5 font-bold text-cream disabled:opacity-50">Ôn điền từ</button></div></div>{review?.feedback && <p role="status" className="mt-4 rounded-2xl bg-sky/15 p-4 text-sm">{review.feedback.quality}/5 · {review.feedback.feedback}{review.feedback.recorded ? ` · Ôn lại sau ${review.feedback.interval_days} ngày` : " · Chưa lưu được lượt ôn"}</p>}{review?.summary && !review.summary.fill_results && <p className="mt-4 rounded-2xl bg-status-correct/10 p-4 text-sm">Đã ôn {review.summary.reviewed} thẻ · Nhớ {review.summary.correct} · Cần ôn thêm {review.summary.incorrect} · Trung bình {review.summary.average_quality ?? "—"}/5</p>}{review?.summary?.fill_results && <FillResults results={review.summary.fill_results} />}{dueCards.length === 0 && <p className="mt-4 text-sm text-muted">Không có thẻ đến hạn hôm nay.</p>}</> : <><p className="mb-3 text-sm text-muted">Thẻ {review.progress?.current}/{review.progress?.total}</p><div className="mb-5 h-2 rounded-full bg-white/70"><div className="h-full rounded-full bg-orange" style={{ width: `${((review.progress?.current ?? 1) - 1) / (review.progress?.total ?? 1) * 100}%` }} /></div>{review.mode === "flashcard" ? <div className="mx-auto max-w-2xl rounded-[28px] bg-white/70 p-8 text-center"><p className="text-xs font-bold uppercase tracking-widest text-muted">{revealed ? "Mặt sau · bấm để lật lại" : "Mặt trước · bấm để lật thẻ"}</p><button onClick={() => setRevealed(!revealed)} className="my-6 w-full text-3xl font-extrabold">{review.question}</button>{revealed && <><p className="font-semibold">{review.flashcard?.meaning}</p><p className="mt-2 text-muted">{review.flashcard?.collocation}</p><p className="mt-2 text-sm">{review.flashcard?.example}</p><p className="mt-6 text-sm">Bạn nhớ từ này thế nào?</p><div className="mt-3 flex flex-wrap justify-center gap-2">{[["Quên", "rating:0"], ["Khó", "rating:3"], ["Nhớ", "rating:4"], ["Dễ", "rating:5"]].map(([label, answer]) => <button key={answer} disabled={loading} onClick={() => answerReview(answer)} className="rounded-full bg-navy px-4 py-2 font-bold text-cream">{label}</button>)}</div></>}</div> : (review.mode === "recall" || review.mode === "fill_word") ? <div className="mx-auto max-w-2xl rounded-[28px] bg-white/70 p-6"><h2 className="mb-4 text-center text-xl font-bold">{review.question}</h2><input value={recallAnswer} onChange={(event) => setRecallAnswer(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && recallAnswer.trim() && !loading) answerReview(recallAnswer); }} placeholder="Nhập từ hoặc cụm từ bạn nhớ" className="w-full rounded-xl bg-white p-3" /><button disabled={loading || !recallAnswer.trim()} onClick={() => answerReview(recallAnswer)} className="mt-3 rounded-full bg-navy px-4 py-2 font-bold text-cream disabled:opacity-50">Gửi đáp án</button></div> : <div className="mx-auto max-w-2xl rounded-[28px] bg-white/70 p-6"><h2 className="mb-4 text-center text-xl font-bold">{review.question}</h2><div className="grid gap-2">{review.choices?.map((choice, index) => <button key={choice} disabled={loading} onClick={() => answerReview(`choice:${index}`)} className="rounded-2xl bg-white p-4 text-left hover:bg-sky/15">{choice}</button>)}</div></div>}<button disabled={loading} onClick={() => answerReview("skip")} className="mx-auto mt-4 block text-sm font-semibold text-muted underline">Bỏ qua thẻ</button>{review.feedback && <p className="mt-4 rounded-2xl bg-sky/15 p-4 text-sm">{review.feedback.quality}/5 · {review.feedback.feedback}{review.feedback.recorded ? ` · Ôn lại sau ${review.feedback.interval_days} ngày` : ""}</p>}</>}</section>}

    {view === "sentence" && data && <section className={cardClass}>{panel("Luyện đặt câu", "Agent góp ý câu tiếng Anh; bài tập này không thay đổi lịch ôn SRS.")}<SentenceForm cards={data.cards} onSubmit={(cardId, sentence) => run(async () => { setSentenceResult(await api<{ quality: number; feedback: string }>("sentence/grade", { card_id: cardId, sentence })); })} result={sentenceResult} loading={loading} /></section>}

    {view === "add" && data && <AddCardPanel data={data} attemptId={attemptId || data.attempts[0]?.id || ""} setAttemptId={setAttemptId} level={level} setLevel={setLevel} selectedText={selectedText} setSelectedText={setSelectedText} suggestions={suggestions} setSuggestions={setSuggestions} onRefresh={refresh} notify={setToast} />}

    {view === "library" && data && <section className={cardClass}>{panel("Thư viện thẻ", `${data.cards.length} thẻ từ vựng`)}<div className="mb-4 flex flex-wrap gap-2"><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Tìm theo từ" className="rounded-full border border-white bg-white/70 px-4 py-2" /><select value={filter} onChange={(e) => setFilter(e.target.value)} className="rounded-full border border-white bg-white/70 px-4 py-2"><option value="">Tất cả trạng thái</option><option>mới</option><option>đang học</option><option>thuộc</option></select></div><div className="overflow-x-auto"><table className="w-full min-w-[640px] text-left text-sm"><thead className="text-xs uppercase text-muted"><tr><th className="p-3">Từ / nghĩa</th><th className="p-3">Trạng thái</th><th className="p-3">Đến hạn</th><th className="p-3">Lịch sử ôn</th></tr></thead><tbody>{filteredCards.map((card) => <tr key={card.id} className="border-t border-white/60"><td className="p-3"><b>{card.word}</b><br />{card.meaning}<p className="text-xs text-muted">{card.example}</p></td><td className="p-3">{stateOfCard(card)}</td><td className="p-3">{dateLabel(card.due_date)}</td><td className="p-3"><details><summary className="cursor-pointer">Xem lịch sử</summary>{data.reviews.filter((reviewItem) => reviewItem.card_id === card.id).map((item, index) => <p key={`${item.date}-${index}`} className="mt-1 text-xs">{dateLabel(item.date)} · {item.quality}/5 · {item.interval_days} ngày</p>)}</details></td></tr>)}</tbody></table>{filteredCards.length === 0 && <p className="p-5 text-sm text-muted">Không tìm thấy thẻ phù hợp.</p>}</div></section>}
    {toast && <div role="status" className="fixed bottom-5 right-5 z-50 rounded-2xl bg-navy px-5 py-3 text-sm font-semibold text-cream shadow-xl">{toast}</div>}
  </div>;
}

function Metric({ title, value, note }: { title: string; value: string; note: string }) { return <div className="rounded-2xl bg-white/55 p-4"><span className="text-sm text-muted">{title}</span><b className="my-1 block text-3xl">{value}</b><span className="text-xs text-muted">{note}</span></div>; }

function SentenceForm({ cards, onSubmit, result, loading }: { cards: Card[]; onSubmit: (cardId: string, sentence: string) => void; result: { quality: number; feedback: string } | null; loading: boolean }) {
  const [cardId, setCardId] = useState(cards[0]?.id ?? ""); const [sentence, setSentence] = useState("");
  return cards.length ? <><select value={cardId} onChange={(e) => setCardId(e.target.value)} className="mb-3 rounded-full border border-white bg-white/70 px-4 py-2">{cards.map((card) => <option key={card.id} value={card.id}>{card.word} — {card.meaning}</option>)}</select><textarea value={sentence} onChange={(e) => setSentence(e.target.value)} placeholder="Viết một câu tiếng Anh có sử dụng từ đã chọn…" rows={4} className="block w-full rounded-2xl border border-white bg-white/70 p-4" /><button disabled={loading || !sentence.trim()} onClick={() => onSubmit(cardId, sentence)} className="mt-3 rounded-full bg-navy px-5 py-3 font-bold text-cream disabled:opacity-50">Nhận góp ý</button>{result && <p className="mt-4 rounded-2xl bg-sky/15 p-4">{result.quality}/5 · {result.feedback}</p>}</> : <p className="text-sm text-muted">Hãy thêm thẻ trước khi luyện đặt câu.</p>;
}

function AddCardPanel({ data, attemptId, setAttemptId, level, setLevel, selectedText, setSelectedText, suggestions, setSuggestions, onRefresh, notify }: { data: DashboardData; attemptId: string; setAttemptId: (id: string) => void; level: string; setLevel: (level: string) => void; selectedText: string; setSelectedText: (text: string) => void; suggestions: Suggestion[]; setSuggestions: (suggestions: Suggestion[]) => void; onRefresh: () => Promise<void>; notify: (message: string) => void }) {
  const [tab, setTab] = useState<"topic" | "attempt">("topic"); const [topic, setTopic] = useState(""); const [word, setWord] = useState(""); const [meaning, setMeaning] = useState(""); const [collocation, setCollocation] = useState(""); const [example, setExample] = useState(""); const [generated, setGenerated] = useState<Suggestion[]>([]); const [busy, setBusy] = useState(false);
  const doAction = async (action: () => Promise<void>) => { setBusy(true); try { await action(); await onRefresh(); } catch (cause) { notify(cause instanceof Error ? cause.message : "Không thể hoàn thành."); } finally { setBusy(false); } };
  const selectedAttempt = data.attempts.find((attempt) => attempt.id === attemptId);
  const generate = () => doAction(async () => { const result = await api<{ cards: Suggestion[]; generated_count?: number }>("cards/generate", { topic }); setGenerated(result.cards); notify(`Đã tạo ${result.generated_count ?? result.cards.length} thẻ.`); });
  const addManual = () => doAction(async () => { await api("cards/add", { word, meaning, collocation, example }); setWord(""); setMeaning(""); setCollocation(""); setExample(""); notify("Đã thêm thẻ vào SRS."); });
  const suggest = (selected: boolean) => doAction(async () => { if (selected && !selectedText) throw new Error("Hãy kéo chọn một từ hoặc cụm từ trong bài."); const result = await api<{ cards: Suggestion[] }>("attempts/suggest", { attempt_id: attemptId, level, selected: selected ? selectedText : "" }); setSuggestions(selected ? [...suggestions, ...result.cards] : result.cards); if (!result.cards.length) notify("Chưa có gợi ý phù hợp với cấp độ này."); });
  return <section className="glass-card rounded-[24px] p-5"><div className="mb-5"><h1 className="text-2xl font-extrabold">Thêm thẻ từ vựng</h1><div className="mt-4 flex gap-2"><button onClick={() => setTab("topic")} className={`rounded-full px-4 py-2 text-sm font-bold ${tab === "topic" ? "bg-navy text-cream" : "bg-white/70"}`}>Theo chủ đề</button><button onClick={() => setTab("attempt")} className={`rounded-full px-4 py-2 text-sm font-bold ${tab === "attempt" ? "bg-navy text-cream" : "bg-white/70"}`}>Từ bài đã làm</button></div></div>
    {tab === "topic" ? <><p className="mb-3 text-sm text-muted">Agent tạo tối đa 3 thẻ theo chủ đề hoặc bạn có thể thêm một thẻ riêng.</p><div className="flex flex-wrap gap-2"><input value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={100} placeholder="Ví dụ: environment" className="min-w-56 flex-1 rounded-full border border-white bg-white/70 px-4 py-2" /><button disabled={busy || !topic.trim()} onClick={() => void generate()} className="rounded-full bg-navy px-4 py-2 font-bold text-cream disabled:opacity-50">Tạo thẻ theo chủ đề</button></div>{generated.map((card) => <SuggestionRow key={card.word} card={card} onSave={() => void doAction(async () => { await api("cards/add", card); setGenerated(generated.filter((item) => item.word !== card.word)); notify(`Đã thêm “${card.word}” vào SRS.`); })} />)}<h2 className="mb-3 mt-7 font-bold">Thêm một thẻ</h2><div className="grid gap-2 md:grid-cols-2"><input value={word} onChange={(e) => setWord(e.target.value)} placeholder="Từ" className="rounded-full border border-white bg-white/70 px-4 py-2" /><input value={meaning} onChange={(e) => setMeaning(e.target.value)} placeholder="Nghĩa" className="rounded-full border border-white bg-white/70 px-4 py-2" /><input value={collocation} onChange={(e) => setCollocation(e.target.value)} placeholder="Collocation" className="rounded-full border border-white bg-white/70 px-4 py-2" /><input value={example} onChange={(e) => setExample(e.target.value)} placeholder="Câu ví dụ chứa từ đích" className="rounded-full border border-white bg-white/70 px-4 py-2" /></div><button disabled={busy} onClick={() => void addManual()} className="mt-3 rounded-full bg-orange px-5 py-3 font-bold disabled:opacity-50">Thêm thẻ</button><button disabled={busy} onClick={() => void doAction(async () => { const word = window.prompt("Unique word for the retry eval"); if (!word?.trim()) return; const result = await api<{ notice: string }>("eval/storage-retry", { word: word.trim(), meaning: "temporary storage retry evaluation", example: `${word.trim()} is useful.` }); notify(result.notice); })} className="ml-2 mt-3 rounded-full bg-sky/30 px-5 py-3 font-bold disabled:opacity-50">Eval: temporary storage failure + retry</button></> : <><p className="mb-3 text-sm text-muted">Chọn bài mẫu, cấp độ mong muốn, hoặc kéo chọn một cụm từ trong đoạn văn.</p><div className="mb-3 flex flex-wrap items-center gap-3"><select value={attemptId} onChange={(e) => { setAttemptId(e.target.value); setSelectedText(""); setSuggestions([]); }} className="max-w-full rounded-full border border-white bg-white/70 px-4 py-2">{data.attempts.map((attempt) => <option key={attempt.id} value={attempt.id}>{attempt.title}</option>)}</select><label className="text-sm">Cấp độ <select value={level} onChange={(e) => setLevel(e.target.value)} className="ml-1 rounded-full border border-white bg-white/70 px-3 py-2">{["A1", "A2", "B1", "B2", "C1", "C2"].map((item) => <option key={item}>{item}</option>)}</select></label><button disabled={busy || !attemptId} onClick={() => void suggest(false)} className="rounded-full bg-navy px-4 py-2 font-bold text-cream disabled:opacity-50">Gợi ý từ trong bài</button></div><div onMouseUp={() => { const selection = window.getSelection()?.toString().trim() ?? ""; if (selection.length > 0 && selection.length <= 80) setSelectedText(selection); }} onKeyUp={() => { const selection = window.getSelection()?.toString().trim() ?? ""; if (selection.length > 0 && selection.length <= 80) setSelectedText(selection); }} className="select-text rounded-2xl bg-white/70 p-5 text-sm leading-8">{selectedAttempt?.text ?? "Chưa có bài mẫu."}</div><div className="mt-3 flex flex-wrap items-center gap-3"><span className="text-sm text-muted">{selectedText ? `Đã chọn: ${selectedText}` : "Kéo chọn một từ hoặc cụm từ trong bài"}</span><button disabled={busy || !selectedText} onClick={() => void suggest(true)} className="rounded-full bg-orange px-4 py-2 font-bold disabled:opacity-50">Gợi ý cho phần đã chọn</button></div><p className="mt-3 text-xs text-muted">Cấp độ là ước lượng của LLM, chưa được từ điển xác minh.</p>{suggestions.map((card, index) => <SuggestionRow key={`${card.word}-${index}`} card={card} onSave={() => void doAction(async () => { await api("cards/add", card); setSuggestions(suggestions.filter((_, i) => i !== index)); notify(`Đã thêm “${card.word}” vào SRS.`); })} />)}</>}
  </section>;
}

function SuggestionRow({ card, onSave }: { card: Suggestion; onSave: () => void }) { return <div className="mt-3 rounded-2xl bg-white/65 p-4"><b>{card.word}</b> · {card.meaning}<p className="text-sm text-muted">{card.collocation}</p><p className="text-sm">{card.example}</p><span className="mt-2 inline-block rounded-full bg-sky/20 px-3 py-1 text-xs">{card.estimated_level ?? "Cấp độ chưa rõ"} · LLM ước lượng</span><a className="ml-3 text-sm text-navy underline" target="_blank" rel="noopener noreferrer" href={`https://dictionary.cambridge.org/dictionary/english/${encodeURIComponent(card.word)}`}>Tra Cambridge ↗</a><button onClick={onSave} className="ml-3 rounded-full bg-navy px-3 py-1.5 text-xs font-bold text-cream">Thêm vào SRS</button></div>; }
