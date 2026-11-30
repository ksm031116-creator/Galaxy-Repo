import { describe, expect, it } from "vitest";
import { FpsStats } from "../../src/galaxy/core/fps";

describe("FpsStats", () => {
  it("averages the samples of the window", () => {
    const s = new FpsStats(3);
    [60, 30, 45].forEach((v) => s.add(v));
    expect(s.average()).toBeCloseTo(45);
    expect(s.min()).toBe(30);
  });
  it("forgets old samples", () => {
    const s = new FpsStats(2);
    [10, 60, 60].forEach((v) => s.add(v));
    expect(s.average()).toBe(60);
    expect(s.min()).toBe(60);
  });
  it("is zero when empty", () => {
    const s = new FpsStats(30);
    expect(s.average()).toBe(0);
    expect(s.min()).toBe(0);
  });
  it("says whether the NFR04 target is met (30 fps at 1000, 15 fps at 5000)", () => {
    const s = new FpsStats(30);
    s.add(40);
    expect(s.meets(1000)).toBe(true);
    expect(s.meets(5000)).toBe(true);
    const slow = new FpsStats(30);
    slow.add(20);
    expect(slow.meets(1000)).toBe(false);
    expect(slow.meets(5000)).toBe(true);
    const bad = new FpsStats(30);
    bad.add(10);
    expect(bad.meets(5000)).toBe(false);
  });
});
