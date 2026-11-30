import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { daysBetween, formatBand, formatDate, weekdayName } from "@/lib/format";
import { exerciseCards, learnerCards } from "./exercises";
import { bandHistory, weaknesses, weekPlan } from "./learner";
import { reviewCases } from "./reviews";
import { speakingExercises } from "./speaking";

describe("mock kế hoạch và tiến độ", () => {
  it("mỗi việc trong kế hoạch truy ngược được về một điểm yếu đã ghi (UC06)", () => {
    const ids = new Set(weaknesses.map((w) => w.id));
    for (const item of weekPlan.flatMap((d) => d.items)) {
      if (item.weaknessId !== null) expect(ids.has(item.weaknessId)).toBe(true);
    }
    expect(weekPlan.flatMap((d) => d.items).filter((i) => i.weaknessId).length).toBeGreaterThan(0);
  });

  it("mọi band trên biểu đồ có bài làm và đường dẫn (UC07)", () => {
    for (const points of Object.values(bandHistory)) {
      for (const p of points) {
        expect(p.attempt).not.toBe("");
        expect(p.href.startsWith("/")).toBe(true);
      }
    }
  });
});

describe("mock Speaking", () => {
  const agentCards = readFileSync("../backend/src/ielts_agent/modules/speaking/questions.py", "utf8");

  it("mỗi bộ đề trỏ tới một cue card có thật ở agent Speaking", () => {
    for (const set of speakingExercises) expect(agentCards).toContain(`"id": "${set.cueCardId}"`);
  });

  it("tên thẻ theo dạng Speaking: <title> (ui-rules #9)", () => {
    expect(exerciseCards.find((c) => c.id === "sp-002")?.title).toBe("Speaking: A place to return to");
  });

  it("người học chỉ thấy bộ đề đã xác nhận", () => {
    const ids = learnerCards("speaking").map((c) => c.id);
    expect(ids).toContain("sp-002");
    expect(ids).not.toContain("sp-006");
  });
});

describe("mock duyệt điểm", () => {
  it("dẫn chứng của hai giám khảo có thật trong bài làm", () => {
    for (const c of reviewCases) {
      for (const row of c.criteria) {
        expect(c.response).toContain(row.evidenceA);
        expect(c.response).toContain(row.evidenceB);
      }
    }
  });
});

describe("định dạng ngày và band", () => {
  it("ngày yyyy-MM-dd hiểu theo giờ Việt Nam", () => {
    expect(formatDate("2026-11-13")).toBe("13/11/2026");
    expect(weekdayName("2026-11-13")).toBe("Thứ sáu");
    expect(daysBetween("2026-11-13", "2026-11-20")).toBe(7);
  });

  it("band chưa có hiện gạch ngang", () => {
    expect(formatBand(null)).toBe("—");
    expect(formatBand(6)).toBe("6.0");
  });
});

describe("mock kế hoạch tuần", () => {
  it("ngày nghỉ trong kế hoạch khớp ngày nghỉ của hồ sơ", async () => {
    const { mockProfile } = await import("./learner");
    for (const day of weekPlan) {
      const weekday = new Date(`${day.date}T12:00:00+07:00`).getUTCDay();
      expect(Boolean(day.rest)).toBe(mockProfile.restDays.includes(weekday));
    }
  });
});
