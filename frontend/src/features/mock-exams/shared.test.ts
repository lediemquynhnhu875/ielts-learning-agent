import { describe, expect, it } from "vitest";
import { safeAddress, safeImageAddress } from "./shared";

describe("mock exam image addresses", () => {
  it("allows the inline raster formats used by Writing seed data", () => {
    for (const type of ["png", "jpeg", "webp"]) {
      const picture = `data:image/${type};base64,AA==`;
      expect(safeImageAddress(picture)).toBe(picture);
      expect(safeAddress(picture)).toBeNull();
    }
  });

  it("rejects other inline contents and still supports ordinary images", () => {
    expect(safeImageAddress("data:image/svg+xml;base64,AA==")).toBeNull();
    expect(safeImageAddress("data:image/png;base64,invalid!")).toBeNull();
    expect(safeImageAddress("/chart.png")).toBe("/chart.png");
  });
});
