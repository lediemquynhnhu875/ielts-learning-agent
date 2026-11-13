import { describe, expect, it } from "vitest";
import { DEMO_USER, isAuthorized } from "./basic-auth";

const header = (user: string, pass: string) => `Basic ${btoa(`${user}:${pass}`)}`;

describe("isAuthorized", () => {
  it("chấp nhận đúng tài khoản và mật khẩu", () => {
    expect(isAuthorized(header(DEMO_USER, "s3cret"), "s3cret")).toBe(true);
  });

  it.each([
    [null],
    ["Bearer abc"],
    ["Basic !!!"],
    [header(DEMO_USER, "wrong")],
    [header("someone", "s3cret")],
    [header(DEMO_USER, "s3cret-longer")],
    [header(DEMO_USER, "s3cre")],
  ])("từ chối %s", (value) => {
    expect(isAuthorized(value, "s3cret")).toBe(false);
  });
});
