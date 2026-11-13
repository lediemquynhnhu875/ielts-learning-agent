"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { Panel, pillClass } from "@/components/ui";
import { SyntheticSource } from "@/features/demo/states";
import { updateDemoProfile, type DemoLearner } from "@/lib/api/demo";
import { ApiError } from "@/lib/api/errors";
import { daysBetween, formatBand } from "@/lib/format";
import { storageGet, storageSet } from "@/lib/storage";
import { planToday } from "@/mock-data/learner";

/** Cài đặt chỉ lưu trong trình duyệt (quyền riêng tư); speaking-start đọc cùng khóa. */
const KEY = "learner-profile";
const BANDS = [4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9];
const WEEKDAYS = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"];
const WEEKDAY_NAMES = ["Chủ nhật", "Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy"];

export type GoalForm = { targetBand: number; examDate: string | null; hoursPerWeek: number; restDays: number[] };

export function goalFromLearner(learner: DemoLearner): GoalForm {
  return {
    targetBand: learner.target_band ?? 6.5,
    examDate: learner.exam_date,
    hoursPerWeek: learner.hours_per_week ?? 5,
    restDays: learner.rest_weekdays,
  };
}

/** Phút mỗi ngày học, suy ra từ giờ mỗi tuần và số ngày học (chỉ để hiển thị). */
export function minutesPerStudyDay(hoursPerWeek: number, restDays: number[]): number | null {
  const studyDays = 7 - restDays.length;
  return studyDays > 0 ? Math.round((hoursPerWeek * 60) / studyDays) : null;
}

/**
 * Mục tiêu và lịch học (UC06 bước 5, 3a, 3b) và quyền riêng tư (lưu audio, xóa dữ liệu).
 * Mục tiêu, ngày thi và lịch học đọc và lưu vào hồ sơ trong PostgreSQL (synthetic_demo), cùng nguồn với
 * trang chủ và Thống kê. Lựa chọn lưu audio chỉ giữ trong trình duyệt.
 */
export function LearnerSettings({ learner }: { learner: DemoLearner }) {
  const router = useRouter();
  const [goal, setGoal] = useState<GoalForm>(() => goalFromLearner(learner));
  const [saveAudio, setSaveAudio] = useState(false);
  const [saved, setSaved] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const ids = { target: useId(), date: useId(), hours: useId(), audio: useId() };

  useEffect(() => {
    try {
      const stored = JSON.parse(storageGet(KEY) ?? "{}") as { saveAudio?: unknown };
      // eslint-disable-next-line react-hooks/set-state-in-effect -- đọc localStorage sau khi mount để khớp HTML server
      if (typeof stored.saveAudio === "boolean") setSaveAudio(stored.saveAudio);
    } catch {
      // Dữ liệu hỏng thì dùng mặc định.
    }
  }, []);

  const update = (patch: Partial<GoalForm>) => {
    setGoal((g) => ({ ...g, ...patch }));
    setSaved("");
    setError("");
  };

  const overall = learner.overall_band;
  const daysLeft = goal.examDate ? daysBetween(planToday, goal.examDate) : null;
  const gap = overall === null ? null : goal.targetBand - overall;
  // UC06 3a: mục tiêu khó đạt trong thời gian còn lại (ước chừng 0,5 band mỗi 2 tháng học đều).
  const unrealistic = gap !== null && daysLeft !== null && gap > 0 && daysLeft < (gap / 0.5) * 60;
  const studyDays = 7 - goal.restDays.length;
  const perDay = minutesPerStudyDay(goal.hoursPerWeek, goal.restDays);

  async function submit() {
    setBusy(true);
    setSaved("");
    setError("");
    try {
      await updateDemoProfile(learner.learner_id, {
        target_band: goal.targetBand,
        exam_date: goal.examDate,
        hours_per_week: goal.hoursPerWeek,
        rest_weekdays: goal.restDays,
      });
      storageSet(KEY, JSON.stringify({ saveAudio }));
      setSaved("Đã lưu vào hồ sơ. Trang chủ và Thống kê dùng mục tiêu, lịch học mới.");
      router.refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Chưa lưu được. Thử lại sau.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
      <form
        className="flex flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div className="-mb-2 px-2">
          <SyntheticSource learnerId={learner.learner_id} />
        </div>
        <Panel title="Mục tiêu">
          <div className="grid gap-4 sm:grid-cols-2">
            <label htmlFor={ids.target} className="flex flex-col gap-1.5 text-sm font-semibold">
              Band mục tiêu
              <select
                id={ids.target}
                value={goal.targetBand}
                onChange={(e) => update({ targetBand: Number(e.target.value) })}
                className="min-h-11 rounded-[14px] border border-white bg-white/85 px-3 font-normal"
              >
                {BANDS.map((b) => (
                  <option key={b} value={b}>
                    {formatBand(b)}
                  </option>
                ))}
              </select>
            </label>
            <label htmlFor={ids.date} className="flex flex-col gap-1.5 text-sm font-semibold">
              Ngày thi dự kiến
              <input
                id={ids.date}
                type="date"
                min={planToday}
                value={goal.examDate ?? ""}
                onChange={(e) => update({ examDate: e.target.value || null })}
                className="min-h-11 rounded-[14px] border border-white bg-white/85 px-3 font-normal"
              />
              <span className="text-xs font-normal text-muted">Để trống nếu chưa có: kế hoạch lập cuốn chiếu theo tuần.</span>
            </label>
          </div>
          {unrealistic && (
            <p role="alert" className="mt-4 rounded-[16px] bg-orange/30 px-4 py-3 text-sm text-status-spare-text">
              Còn {daysLeft} ngày, cần tăng {gap!.toFixed(1)} band so với điểm ước lượng hiện tại ({formatBand(overall)}). Mục tiêu này khó đạt;
              cân nhắc band {formatBand(Math.min(9, overall! + Math.max(0.5, Math.floor((daysLeft! / 60) * 2) / 4)))} hoặc lùi ngày thi.
            </p>
          )}
        </Panel>

        <Panel title="Lịch học">
          <div className="flex flex-col gap-4">
            <label htmlFor={ids.hours} className="flex flex-col gap-1.5 text-sm font-semibold">
              Thời lượng mỗi tuần: {goal.hoursPerWeek} giờ
              <input
                id={ids.hours}
                type="range"
                min={0.5}
                max={40}
                step={0.5}
                value={goal.hoursPerWeek}
                onChange={(e) => update({ hoursPerWeek: Number(e.target.value) })}
                className="accent-navy"
              />
            </label>
            <fieldset>
              <legend className="mb-1.5 text-sm font-semibold">Ngày nghỉ</legend>
              <div className="flex flex-wrap gap-2">
                {WEEKDAYS.map((day, i) => {
                  const on = goal.restDays.includes(i);
                  return (
                    <label
                      key={day}
                      className={`grid min-h-11 min-w-11 cursor-pointer place-items-center rounded-full px-3 text-sm font-semibold has-focus-visible:outline-2 has-focus-visible:outline-navy ${
                        on ? "bg-navy text-cream" : "border border-white bg-white/70"
                      }`}
                    >
                      <input
                        type="checkbox"
                        className="sr-only"
                        checked={on}
                        aria-label={WEEKDAY_NAMES[i]}
                        onChange={() => update({ restDays: on ? goal.restDays.filter((d) => d !== i) : [...goal.restDays, i].sort() })}
                      />
                      {day}
                    </label>
                  );
                })}
              </div>
              <p className="mt-1.5 text-xs text-muted">
                {studyDays === 0
                  ? "Cần ít nhất một ngày học để lập kế hoạch."
                  : `${studyDays} ngày học mỗi tuần · khoảng ${perDay} phút mỗi ngày học.`}
              </p>
            </fieldset>
          </div>
        </Panel>

        <Panel title="Speaking">
          <label htmlFor={ids.audio} className="flex items-start gap-3 text-sm">
            <input
              id={ids.audio}
              type="checkbox"
              checked={saveAudio}
              onChange={(e) => {
                setSaveAudio(e.target.checked);
                setSaved("");
              }}
              className="mt-0.5 size-5 accent-navy"
            />
            <span>
              <b>Mặc định cho phép lưu audio khi thi Speaking</b>
              <span className="block text-muted">Không bật thì chỉ lưu transcript. Có thể đổi trong từng phiên thi. Lựa chọn này chỉ lưu trong trình duyệt.</span>
            </span>
          </label>
        </Panel>

        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" className={pillClass("navy")} disabled={studyDays === 0 || busy}>
            {busy ? "Đang lưu…" : "Lưu thay đổi"}
          </button>
          <span aria-live="polite" className="text-sm font-semibold text-status-correct-text">
            {saved}
          </span>
          {error && (
            <span role="alert" className="text-sm font-semibold text-status-rejected-text">
              {error}
            </span>
          )}
        </div>
      </form>

      <div className="flex flex-col gap-5">
        <Panel title="Dữ liệu của bạn">
          <p className="mb-3 text-sm text-muted">
            Xóa lượt làm, kết quả Writing, nháp và cài đặt đang lưu trong trình duyệt này. Hồ sơ trên máy chủ sẽ xóa được khi có tài khoản thật.
          </p>
          <button type="button" className={pillClass("glass")} onClick={() => setConfirming(true)}>
            Xóa dữ liệu
          </button>
        </Panel>
      </div>

      {confirming && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-navy-deep/30 p-4 backdrop-blur-sm" role="presentation">
          <div role="dialog" aria-modal="true" aria-labelledby="delete-title" className="glass-paper w-full max-w-md rounded-[26px] px-6 py-5">
            <h2 id="delete-title" className="text-lg font-bold">
              Xóa toàn bộ dữ liệu trong trình duyệt?
            </h2>
            <p className="mt-2 text-sm text-muted">Lượt làm chưa nộp không mở lại được nữa. Không hoàn tác được.</p>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" autoFocus className={pillClass("glass")} onClick={() => setConfirming(false)}>
                Hủy
              </button>
              <button
                type="button"
                className={`${pillClass("navy")} bg-status-rejected`}
                onClick={() => {
                  try {
                    window.localStorage.clear();
                  } catch {
                    // Trình duyệt chặn lưu trữ: không có gì để xóa.
                  }
                  setSaveAudio(false);
                  setConfirming(false);
                  setSaved("Đã xóa dữ liệu trong trình duyệt.");
                }}
              >
                Xóa dữ liệu
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
