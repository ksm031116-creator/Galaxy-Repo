import { describe, expect, it } from "vitest";
import { generateFakeGalaxy } from "../../src/galaxy/core/fake";
import { buildStarModel } from "../../src/galaxy/core/model";
import { CATEGORY_COLORS, hexToRgb, PENDING_COLOR } from "../../src/galaxy/core/palette";

const NOW = Date.parse("2026-11-30T00:00:00Z");

describe("buildStarModel", () => {
  const g = generateFakeGalaxy(200, { seed: 5, now: NOW });
  const m = buildStarModel(g, NOW);

  it("copies server positions without touching them (no client layout)", () => {
    expect(m.count).toBe(200);
    g.stars.forEach((s, i) => {
      expect(m.positions[i * 3]).toBeCloseTo(s.position[0], 4);
      expect(m.positions[i * 3 + 1]).toBeCloseTo(s.position[1], 4);
      expect(m.positions[i * 3 + 2]).toBeCloseTo(s.position[2], 4);
    });
  });

  it("is identical when built twice from the same data (re-fetch cannot move stars)", () => {
    const m2 = buildStarModel(structuredClone(g), NOW);
    expect(Array.from(m2.positions)).toEqual(Array.from(m.positions));
  });

  it("colours stars by their category, pending stars silver", () => {
    const cat = new Map(g.categories.map((c) => [c.id, c]));
    g.stars.forEach((s, i) => {
      const hex = s.pending ? PENDING_COLOR : CATEGORY_COLORS[(cat.get(s.category_id)!.color_index as number) % 10];
      const [r, gg, b] = hexToRgb(hex);
      expect(m.colors[i * 3]).toBeCloseTo(r, 5);
      expect(m.colors[i * 3 + 1]).toBeCloseTo(gg, 5);
      expect(m.colors[i * 3 + 2]).toBeCloseTo(b, 5);
    });
  });

  it("maps document ids to indexes", () => {
    expect(m.idToIndex.get(g.stars[17].document_id)).toBe(17);
    expect(m.docIds[17]).toBe(g.stars[17].document_id);
  });

  it("handles an empty galaxy", () => {
    const e = buildStarModel({ layout_version: 1, categories: [], stars: [] }, NOW);
    expect(e.count).toBe(0);
    expect(e.positions).toHaveLength(0);
  });

  it("survives a star whose category is unknown", () => {
    const odd = buildStarModel(
      {
        layout_version: 1,
        categories: [],
        stars: [{ document_id: 1, title: "x", category_id: 99, position: [0, 0, 0], pending: false, status: "done", created_at: "2026-11-29T00:00:00Z" }],
      },
      NOW,
    );
    const [r] = hexToRgb(PENDING_COLOR);
    expect(odd.colors[0]).toBeCloseTo(r, 5);
  });
});
