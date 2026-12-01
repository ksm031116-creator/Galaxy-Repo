import { describe, expect, it } from "vitest";
import { computeHighlight, createHighlightOutput, maskForCategories, matchMaskFromIds } from "../../src/galaxy/core/highlight";
import { buildStarModel } from "../../src/galaxy/core/model";
import type { Galaxy } from "../../src/galaxy/core/types";

const NOW = Date.parse("2026-11-30T00:00:00Z");
const galaxy: Galaxy = {
  layout_version: 1,
  categories: [
    { id: 1, parent_id: null, name: "A", color_index: 0, center: [0, 0, 0], document_count: 2, radius: 1, total_document_count: 2 },
    { id: 2, parent_id: 1, name: "A-sub", color_index: 0, center: [1, 0, 0], document_count: 1, radius: 1, total_document_count: 1 },
    { id: 3, parent_id: null, name: "B", color_index: 1, center: [9, 0, 0], document_count: 1, radius: 1, total_document_count: 1 },
  ],
  stars: [
    { document_id: 10, title: "a1", category_id: 1, position: [0, 0, 0], pending: false, status: "done", created_at: "2026-11-29T00:00:00Z" },
    { document_id: 11, title: "a2", category_id: 1, position: [1, 0, 0], pending: false, status: "done", created_at: "2025-01-01T00:00:00Z" },
    { document_id: 12, title: "sub", category_id: 2, position: [1, 1, 0], pending: false, status: "done", created_at: "2026-11-01T00:00:00Z" },
    { document_id: 13, title: "b1", category_id: 3, position: [9, 0, 0], pending: false, status: "done", created_at: "2026-11-29T00:00:00Z" },
    { document_id: 14, title: "wait", category_id: 3, position: [20, 0, 0], pending: true, status: "queued", created_at: "2026-11-29T00:00:00Z" },
  ],
};
const model = buildStarModel(galaxy, NOW);
const none = { hover: -1, selected: -1, matchMask: null, focusMask: null, hiddenMask: null };

describe("computeHighlight", () => {
  it("keeps base brightness when nothing is active", () => {
    const out = createHighlightOutput(model.count);
    computeHighlight(model, none, out);
    expect(Array.from(out.brightness)).toEqual(Array.from(model.baseBrightness));
    expect(Array.from(out.scale)).toEqual([1, 1, 1, 1, 1]);
    expect(Array.from(out.flag).slice(0, 4)).toEqual([0, 0, 0, 0]);
  });

  it("draws pending stars dimmer than any finished star and with the hollow flag", () => {
    expect(model.pending[4]).toBe(1);
    expect(model.baseBrightness[4]).toBeLessThan(Math.min(...Array.from(model.baseBrightness).slice(0, 4)));
    const out = createHighlightOutput(model.count);
    computeHighlight(model, none, out);
    expect(out.flag[4]).toBe(3);
  });

  it("on hover enlarges the star, rings it, keeps its category and dims the rest to 40%", () => {
    const out = createHighlightOutput(model.count);
    computeHighlight(model, { ...none, hover: 0 }, out);
    expect(out.scale[0]).toBeCloseTo(1.5);
    expect(out.flag[0]).toBe(1);
    expect(out.brightness[1]).toBeCloseTo(model.baseBrightness[1]);
    expect(out.brightness[3]).toBeCloseTo(model.baseBrightness[3] * 0.4);
  });

  it("marks the selected star with the selection flag", () => {
    const out = createHighlightOutput(model.count);
    computeHighlight(model, { ...none, selected: 3 }, out);
    expect(out.flag[3]).toBe(2);
    expect(out.scale[3]).toBeCloseTo(1.5);
  });

  it("search: matches become 1.0 / x1.4 / ringed, everything else 25%", () => {
    const out = createHighlightOutput(model.count);
    const mask = matchMaskFromIds(model, [11, 13]);
    computeHighlight(model, { ...none, matchMask: mask }, out);
    expect(out.brightness[1]).toBe(1);
    expect(out.scale[1]).toBeCloseTo(1.4);
    expect(out.flag[1]).toBe(1);
    expect(out.brightness[0]).toBeCloseTo(0.25);
    expect(out.brightness[2]).toBeCloseTo(0.25);
  });

  it("clearing the search (null mask) restores normal brightness", () => {
    const out = createHighlightOutput(model.count);
    computeHighlight(model, { ...none, matchMask: matchMaskFromIds(model, [11]) }, out);
    computeHighlight(model, none, out);
    expect(Array.from(out.brightness)).toEqual(Array.from(model.baseBrightness));
  });

  it("an empty result set dims everything", () => {
    const out = createHighlightOutput(model.count);
    computeHighlight(model, { ...none, matchMask: matchMaskFromIds(model, []) }, out);
    expect(Math.max(...Array.from(out.brightness))).toBeCloseTo(0.25);
  });

  it("ignores unknown ids in a search result", () => {
    const mask = matchMaskFromIds(model, [999, 12]);
    expect(Array.from(mask)).toEqual([0, 0, 1, 0, 0]);
  });

  it("legend focus dims other categories; hidden categories vanish", () => {
    const out = createHighlightOutput(model.count);
    const focus = maskForCategories(model, new Set([3]));
    computeHighlight(model, { ...none, focusMask: focus }, out);
    expect(out.brightness[3]).toBeCloseTo(model.baseBrightness[3]);
    expect(out.brightness[0]).toBeLessThan(model.baseBrightness[0]);
    computeHighlight(model, { ...none, hiddenMask: focus }, out);
    expect(out.brightness[3]).toBe(0);
    expect(out.brightness[0]).toBeCloseTo(model.baseBrightness[0]);
  });
});
