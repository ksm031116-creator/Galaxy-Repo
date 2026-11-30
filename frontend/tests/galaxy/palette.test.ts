import { describe, expect, it } from "vitest";
import {
  CATEGORY_COLORS,
  PENDING_COLOR,
  brightnessForAge,
  colorForIndex,
  hexToRgb,
  recencyTier,
  sizeForTier,
} from "../../src/galaxy/core/palette";

const DAY = 86_400_000;

describe("palette", () => {
  it("has the ten colours of the design reference", () => {
    expect(CATEGORY_COLORS).toHaveLength(10);
    expect(CATEGORY_COLORS[0]).toBe("#e69f00");
    expect(CATEGORY_COLORS[9]).toBe("#c9926b");
  });

  it("maps color_index (0-based) to a colour and wraps past ten", () => {
    expect(colorForIndex(0)).toBe(CATEGORY_COLORS[0]);
    expect(colorForIndex(9)).toBe(CATEGORY_COLORS[9]);
    expect(colorForIndex(10)).toBe(CATEGORY_COLORS[0]);
    expect(colorForIndex(23)).toBe(CATEGORY_COLORS[3]);
  });

  it("uses silver for a missing or invalid colour index", () => {
    expect(colorForIndex(null)).toBe(PENDING_COLOR);
    expect(colorForIndex(undefined)).toBe(PENDING_COLOR);
    expect(colorForIndex(-1)).toBe(PENDING_COLOR);
    expect(colorForIndex(Number.NaN)).toBe(PENDING_COLOR);
  });

  it("converts hex to 0..1 rgb", () => {
    expect(hexToRgb("#ff0000")).toEqual([1, 0, 0]);
    const [r, g, b] = hexToRgb("#e69f00");
    expect(r).toBeCloseTo(0.902, 2);
    expect(g).toBeCloseTo(0.624, 2);
    expect(b).toBe(0);
  });

  it("gives recency tiers with the boundaries of the design reference", () => {
    expect(recencyTier(0)).toBe(0);
    expect(recencyTier(7 * DAY)).toBe(0);
    expect(recencyTier(7 * DAY + 1)).toBe(1);
    expect(recencyTier(30 * DAY)).toBe(1);
    expect(recencyTier(30 * DAY + 1)).toBe(2);
    expect(recencyTier(365 * DAY)).toBe(2);
    expect(recencyTier(365 * DAY + 1)).toBe(3);
  });

  it("treats a future or invalid date as the newest", () => {
    expect(recencyTier(-5 * DAY)).toBe(0);
    expect(brightnessForAge(Number.NaN)).toBe(1);
  });

  it("maps age to brightness 1.0 / 0.8 / 0.6 / 0.4", () => {
    expect(brightnessForAge(1 * DAY)).toBe(1);
    expect(brightnessForAge(20 * DAY)).toBe(0.8);
    expect(brightnessForAge(200 * DAY)).toBe(0.6);
    expect(brightnessForAge(900 * DAY)).toBe(0.4);
  });

  it("makes newer stars larger, never below 2px", () => {
    const sizes = [0, 1, 2, 3].map(sizeForTier);
    expect(sizes).toEqual([...sizes].sort((a, b) => b - a));
    expect(Math.min(...sizes)).toBeGreaterThanOrEqual(2);
  });
});
