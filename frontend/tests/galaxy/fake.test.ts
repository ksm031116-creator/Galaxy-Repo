import { describe, expect, it } from "vitest";
import { fakeSearch, generateFakeGalaxy } from "../../src/galaxy/core/fake";

describe("fake galaxy generator", () => {
  it("is deterministic for the same seed and count", () => {
    const a = generateFakeGalaxy(300, { seed: 7 });
    const b = generateFakeGalaxy(300, { seed: 7 });
    expect(b).toEqual(a);
  });

  it("differs for a different seed", () => {
    const a = generateFakeGalaxy(50, { seed: 1 });
    const b = generateFakeGalaxy(50, { seed: 2 });
    expect(b.stars[0].position).not.toEqual(a.stars[0].position);
  });

  it("returns the contract shape with the requested count", () => {
    const g = generateFakeGalaxy(1000);
    expect(g.stars).toHaveLength(1000);
    expect(g.layout_version).toBe(1);
    const catIds = new Set(g.categories.map((c) => c.id));
    for (const s of g.stars) {
      expect(catIds.has(s.category_id)).toBe(true);
      expect(s.position).toHaveLength(3);
      expect(s.position.every(Number.isFinite)).toBe(true);
      expect(typeof s.pending).toBe("boolean");
      expect(Number.isNaN(Date.parse(s.created_at))).toBe(false);
    }
    for (const c of g.categories) {
      expect(c.center).toHaveLength(3);
      if (c.parent_id !== null) expect(catIds.has(c.parent_id)).toBe(true);
    }
  });

  it("makes unique document ids and a mix of pending stars", () => {
    const g = generateFakeGalaxy(500);
    expect(new Set(g.stars.map((s) => s.document_id)).size).toBe(500);
    const pending = g.stars.filter((s) => s.pending);
    expect(pending.length).toBeGreaterThan(0);
    expect(pending.length).toBeLessThan(100);
    expect(pending.every((s) => s.status !== "done")).toBe(true);
  });

  it("keeps the first stars in place when more are generated (positions are stable)", () => {
    const small = generateFakeGalaxy(100, { seed: 3 });
    const big = generateFakeGalaxy(200, { seed: 3 });
    expect(big.stars.slice(0, 100).map((s) => s.position)).toEqual(small.stars.slice(0, 100).map((s) => s.position));
  });

  it("document counts add up to the finished stars in each category", () => {
    const g = generateFakeGalaxy(400);
    for (const c of g.categories) {
      expect(c.document_count).toBe(g.stars.filter((s) => s.category_id === c.id && !s.pending).length);
    }
  });

  it("fake search matches titles case-insensitively", () => {
    const g = generateFakeGalaxy(60);
    const word = g.stars[5].title.split(" ")[0];
    const ids = fakeSearch(g, word.toUpperCase());
    expect(ids).toContain(g.stars[5].document_id);
    expect(fakeSearch(g, "   ")).toEqual([]);
  });
});
