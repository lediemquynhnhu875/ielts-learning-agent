import { describe, expect, it } from "vitest";
import { demoErrorHint } from "./states";

describe("demoErrorHint", () => {
  it.each([
    [0, "chưa chạy"],
    [502, "chưa chạy"],
    [504, "chưa chạy"],
    [404, "bản cũ"],
    [401, "API_TOKEN"],
    [503, "synthetic_demo"],
    [500, "không xác định"],
  ])("HTTP %i → nguyên nhân chứa “%s”", (status, cause) => {
    expect(demoErrorHint(status).cause).toContain(cause);
  });

  it("gợi ý lệnh chạy backend khi không kết nối được, lệnh nhập dữ liệu khi thiếu schema", () => {
    expect(demoErrorHint(502).fix).toContain("--port 8000");
    expect(demoErrorHint(503).fix).toContain("import_synthetic.py");
  });
});
