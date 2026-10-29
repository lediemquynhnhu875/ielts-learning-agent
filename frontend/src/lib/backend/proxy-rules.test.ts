import { describe, expect, it } from "vitest";
import { resolveBackendPath } from "./proxy-rules";

const ID = "5b0c2a7e-1f4d-4c8a-9d3e-2a6b7c8d9e0f";

describe("resolveBackendPath", () => {
  it("cho phép tạo bài bằng POST /exercises", () => {
    expect(resolveBackendPath("POST", ["exercises"])).toBe("/api/exercises");
  });

  it("cho phép đọc bài, đáp án và trace bằng GET với UUID", () => {
    expect(resolveBackendPath("GET", ["exercises", ID])).toBe(`/api/exercises/${ID}`);
    expect(resolveBackendPath("GET", ["exercises", ID, "answers"])).toBe(`/api/exercises/${ID}/answers`);
    expect(resolveBackendPath("GET", ["traces", ID])).toBe(`/api/traces/${ID}`);
  });

  it("từ chối sai phương thức", () => {
    expect(resolveBackendPath("GET", ["exercises"])).toBeNull();
    expect(resolveBackendPath("POST", ["exercises", ID])).toBeNull();
    expect(resolveBackendPath("DELETE", ["traces", ID])).toBeNull();
  });

  it("từ chối id không phải UUID (chặn chèn đường dẫn)", () => {
    expect(resolveBackendPath("GET", ["exercises", ".."])).toBeNull();
    expect(resolveBackendPath("GET", ["exercises", "../health"])).toBeNull();
    expect(resolveBackendPath("GET", ["traces", "abc"])).toBeNull();
    expect(resolveBackendPath("GET", ["exercises", `${ID}?x=1`])).toBeNull();
  });

  it("từ chối endpoint không nằm trong danh sách", () => {
    expect(resolveBackendPath("GET", ["health"])).toBeNull();
    expect(resolveBackendPath("GET", ["docs"])).toBeNull();
    expect(resolveBackendPath("GET", ["exercises", ID, "answers", "extra"])).toBeNull();
    expect(resolveBackendPath("GET", [])).toBeNull();
  });
});
