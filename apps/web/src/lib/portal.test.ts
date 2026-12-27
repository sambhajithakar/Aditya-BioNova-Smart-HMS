import { describe, expect, it } from "vitest";
import { safeSlug, slotsByHour } from "./portal";

describe("portal helpers", () => {
  it("accepts only plain slugs", () => {
    expect(safeSlug("sunrise-clinic")).toBe("sunrise-clinic");
    expect(safeSlug("../auth/login")).toBeNull();
    expect(safeSlug("A")).toBeNull();
  });
  it("groups available slots by hour", () => {
    const g = slotsByHour([
      { starts_at: "2026-12-28T09:00:00Z", ends_at: "2026-12-28T09:15:00Z", available: true },
      { starts_at: "2026-12-28T09:15:00Z", ends_at: "2026-12-28T09:30:00Z", available: false },
      { starts_at: "2026-12-28T09:30:00Z", ends_at: "2026-12-28T09:45:00Z", available: true },
      { starts_at: "2026-12-28T10:00:00Z", ends_at: "2026-12-28T10:15:00Z", available: true },
    ], "UTC");
    expect(g.map(([h, s]) => [h, s.length])).toEqual([["09", 2], ["10", 1]]);
  });
});
