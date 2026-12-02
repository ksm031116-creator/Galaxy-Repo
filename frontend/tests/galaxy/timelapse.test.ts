// 은하 타임랩스(FR119): 별이 태어난 때(born_at, 없으면 created_at) 순서로 은하가 자라는 계산.
import { describe, expect, it } from "vitest";
import { computeHighlight, createHighlightOutput, MATCH_SCALE } from "../../src/galaxy/core/highlight";
import { buildStarModel } from "../../src/galaxy/core/model";
import { bornCount, buildTimelapse, cutoffAt, freshMask, orMasks, unbornMask } from "../../src/galaxy/core/timelapse";
import type { Galaxy, GalaxyStar } from "../../src/galaxy/core/types";

const SAVED = "2026-12-01T05:00:00Z";
const star = (id: number, born_at?: string, created_at = SAVED): GalaxyStar => ({
  document_id: id,
  title: `s${id}`,
  category_id: 1,
  position: [id, 0, 0],
  pending: false,
  status: "done",
  created_at,
  ...(born_at ? { born_at } : {}),
});
const galaxyOf = (stars: GalaxyStar[]): Galaxy => ({
  layout_version: 1,
  categories: [{ id: 1, parent_id: null, name: "A", color_index: 0, center: [0, 0, 0], document_count: stars.length, total_document_count: stars.length, radius: 10 }],
  stars,
});
const ms = (iso: string) => Date.parse(iso);

describe("buildTimelapse", () => {
  it("uses born_at, falls back to created_at, and spans the earliest to the latest", () => {
    const tl = buildTimelapse(galaxyOf([star(1, "2025-09-10T00:00:00Z"), star(2, "2026-10-01T00:00:00Z"), star(3)]))!;
    expect(Array.from(tl.born)).toEqual([ms("2025-09-10T00:00:00Z"), ms("2026-10-01T00:00:00Z"), ms(SAVED)]);
    expect(tl.start).toBe(ms("2025-09-10T00:00:00Z"));
    expect(tl.end).toBe(ms(SAVED));
  });

  it("has nothing to play without stars or without any readable date", () => {
    expect(buildTimelapse(galaxyOf([]))).toBeNull();
    expect(buildTimelapse(galaxyOf([star(1, "nope", "nope")]))).toBeNull();
  });

  it("always shows a star whose date cannot be read", () => {
    const tl = buildTimelapse(galaxyOf([star(1, "nope", "nope"), star(2, "2025-09-10T00:00:00Z"), star(3, "2026-01-01T00:00:00Z")]))!;
    expect(Array.from(unbornMask(tl, tl.start))).toEqual([0, 0, 1]);
  });
});

describe("cutoff, masks and counts", () => {
  const tl = buildTimelapse(
    galaxyOf([star(1, "2025-01-01T00:00:00Z"), star(2, "2025-07-01T00:00:00Z"), star(3, "2025-12-31T00:00:00Z"), star(4, "2026-01-01T00:00:00Z")]),
  )!;

  it("moves the cutoff from the first birth to the last and clamps outside 0..1", () => {
    expect(cutoffAt(tl, 0)).toBe(tl.start);
    expect(cutoffAt(tl, 1)).toBe(tl.end);
    expect(cutoffAt(tl, 0.5)).toBe(tl.start + (tl.end - tl.start) / 2);
    expect(cutoffAt(tl, -1)).toBe(tl.start);
    expect(cutoffAt(tl, 2)).toBe(tl.end);
  });

  it("hides the stars not yet born and counts the born ones", () => {
    expect(Array.from(unbornMask(tl, tl.start))).toEqual([0, 1, 1, 1]);
    expect(bornCount(tl, tl.start)).toBe(1);
    const mid = ms("2025-07-01T00:00:00Z");
    expect(Array.from(unbornMask(tl, mid))).toEqual([0, 0, 1, 1]);
    expect(bornCount(tl, mid)).toBe(2);
    expect(Array.from(unbornMask(tl, tl.end))).toEqual([0, 0, 0, 0]);
    expect(bornCount(tl, tl.end)).toBe(4);
  });

  it("marks only the stars born within the window just before the cutoff as fresh", () => {
    const day = 86_400_000;
    expect(Array.from(freshMask(tl, ms("2026-01-01T00:00:00Z"), 2 * day))).toEqual([0, 0, 1, 1]);
    expect(Array.from(freshMask(tl, ms("2025-12-30T00:00:00Z"), 2 * day))).toEqual([0, 0, 0, 0]);
  });

  it("joins two hide masks; either can be missing", () => {
    expect(orMasks(null, null)).toBeNull();
    const a = Uint8Array.from([1, 0, 0]);
    const b = Uint8Array.from([0, 0, 1]);
    expect(orMasks(a, null)).toBe(a);
    expect(orMasks(null, b)).toBe(b);
    expect(Array.from(orMasks(a, b)!)).toEqual([1, 0, 1]);
  });
});

describe("fresh stars in the highlight", () => {
  const g = galaxyOf([star(1, "2025-01-01T00:00:00Z"), star(2, "2025-06-01T00:00:00Z")]);
  const model = buildStarModel(g, ms(SAVED));
  const base = { hover: -1, selected: -1, matchMask: null, focusMask: null, hiddenMask: null };

  it("lights up a fresh star at full brightness and match size", () => {
    const out = createHighlightOutput(model.count);
    computeHighlight(model, { ...base, freshMask: Uint8Array.from([0, 1]) }, out);
    expect(out.brightness[1]).toBe(1);
    expect(out.scale[1]).toBeCloseTo(MATCH_SCALE, 5); // Float32Array 에 담겨 1.4 가 조금 달라진다
    expect(out.scale[0]).toBe(1);
  });

  it("keeps a hidden star hidden even when it is fresh", () => {
    const out = createHighlightOutput(model.count);
    computeHighlight(model, { ...base, freshMask: Uint8Array.from([0, 1]), hiddenMask: Uint8Array.from([0, 1]) }, out);
    expect(out.brightness[1]).toBe(0);
  });
});
