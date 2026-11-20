import { describe, expect, it } from "vitest";
import { weakestDimension } from "@/features/demo/labels";
import type { DemoLearner } from "@/lib/api/demo";
import { goalFromLearner, minutesPerStudyDay } from "./learner-settings";

const learner = {
  learner_id: "L-0027", target_band: 8, exam_date: "2027-02-07", hours_per_week: 8, rest_weekdays: [0, 6],
} as DemoLearner;

describe("Cài đặt đọc cùng hồ sơ PostgreSQL", () => {
  it("lấy mục tiêu, ngày thi, giờ/tuần và ngày nghỉ từ hồ sơ, không làm tròn", () => {
    expect(goalFromLearner(learner)).toEqual({ targetBand: 8, examDate: "2027-02-07", hoursPerWeek: 8, restDays: [0, 6] });
  });

  it("dùng mặc định khi hồ sơ thiếu mục tiêu hoặc giờ học", () => {
    expect(goalFromLearner({ ...learner, target_band: null, hours_per_week: null })).toMatchObject({ targetBand: 6.5, hoursPerWeek: 5 });
  });

  it("suy ra phút mỗi ngày học từ giờ/tuần và số ngày học", () => {
    expect(minutesPerStudyDay(8, [0, 6])).toBe(96);
    expect(minutesPerStudyDay(7, [])).toBe(60);
    expect(minutesPerStudyDay(5, [0, 1, 2, 3, 4, 5, 6])).toBeNull();
  });
});

describe("weakestDimension", () => {
  it("chọn tiêu chí thấp nhất, bỏ giá trị null", () => {
    expect(weakestDimension({ grammar: 6, task_response: 5, coherence: null })).toBe("Task Response");
    expect(weakestDimension({})).toBeNull();
  });
});
