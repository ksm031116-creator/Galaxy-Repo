// 카테고리로 확대해 들어가기(FR118)의 순수 계산: 새 칸 채우기, 범례, 색 다시 칠하기, 주소.
import { describe, expect, it } from "vitest";
import {
  DIRECT_COLOR,
  childCategories,
  drillLegend,
  focusSphere,
  normalizeGalaxy,
  parseCategoryParam,
  recolorForFocus,
  withCategoryParam,
} from "../../src/galaxy/core/drill";
import { generateFakeGalaxy } from "../../src/galaxy/core/fake";
import { buildStarModel } from "../../src/galaxy/core/model";
import { CATEGORY_COLORS, hexToRgb } from "../../src/galaxy/core/palette";
import type { Galaxy } from "../../src/galaxy/core/types";

const NOW = Date.parse("2026-11-30T00:00:00Z");
const star = (document_id: number, category_id: number, position: [number, number, number], pending = false) => ({
  document_id, title: `t${document_id}`, category_id, position, pending, status: pending ? "queued" : "done", created_at: "2026-11-29T00:00:00Z",
});

/** 서버 기록(새 칸이 없던 때)과 같은 모양: 연구 > 자율 지게차 > 논문, 학습 */
function oldShape(): Galaxy {
  return {
    layout_version: 1,
    categories: [
      { id: 1, parent_id: null, name: "연구", color_index: 0, center: [0, 0, 0], document_count: 1 },
      { id: 2, parent_id: 1, name: "자율 지게차", color_index: 0, center: [30, 0, 0], document_count: 2 },
      { id: 3, parent_id: 2, name: "논문", color_index: 0, center: [40, 0, 0], document_count: 1 },
      { id: 4, parent_id: null, name: "학습", color_index: 1, center: [-100, 0, 0], document_count: 1 },
    ] as unknown as Galaxy["categories"],
    stars: [star(10, 1, [2, 0, 0]), star(11, 2, [30, 0, 5]), star(12, 2, [31, 0, 0]), star(13, 3, [40, 0, 3]), star(14, 4, [-100, 0, 1]), star(15, 4, [900, 0, 0], true)],
  };
}

describe("normalizeGalaxy", () => {
  it("fills radius and total_document_count when the server did not send them", () => {
    const g = normalizeGalaxy(oldShape());
    const by = new Map(g.categories.map((c) => [c.id, c]));
    expect([1, 2, 3, 4].map((id) => by.get(id)!.total_document_count)).toEqual([4, 3, 1, 1]);
    // 논문(별 3만큼 떨어짐)을 품은 자율 지게차는 중심 거리 10 + 논문 반지름 이상
    expect(by.get(3)!.radius).toBeGreaterThanOrEqual(3);
    expect(by.get(2)!.radius).toBeGreaterThanOrEqual(10 + by.get(3)!.radius);
    expect(by.get(1)!.radius).toBeGreaterThanOrEqual(30 + by.get(2)!.radius);
    // 처리 중 별은 묶음 크기에 넣지 않는다
    expect(by.get(4)!.radius).toBeLessThan(100);
    expect(g.categories.every((c) => c.radius > 0)).toBe(true);
  });

  it("keeps the values the server sent", () => {
    const raw = oldShape();
    raw.categories = raw.categories.map((c) => ({ ...c, radius: 77, total_document_count: 99 }));
    const g = normalizeGalaxy(raw);
    expect(g.categories.every((c) => c.radius === 77 && c.total_document_count === 99)).toBe(true);
  });
});

describe("drill legend and children", () => {
  const g = normalizeGalaxy(oldShape());

  it("at the top it is the top-level legend; inside it lists the direct children and the direct count", () => {
    expect(childCategories(g.categories, null).map((c) => c.name)).toEqual(["연구", "학습"]);
    expect(childCategories(g.categories, 1).map((c) => c.name)).toEqual(["자율 지게차"]);
    const top = drillLegend(g.categories, null, "기타");
    expect(top.entries.map((e) => e.name)).toEqual(["연구", "학습"]);
    expect(top.direct).toBe(0);
    const inside = drillLegend(g.categories, 1, "기타");
    expect(inside.entries.map((e) => [e.name, e.count, e.categoryId])).toEqual([["자율 지게차", 3, 2]]);
    expect(inside.direct).toBe(1);
    expect([...inside.entries[0].categoryIds].sort()).toEqual([2, 3]);
  });

  it("gives each child its own colour and groups more than ten into other", () => {
    const cats = [{ id: 1, parent_id: null, name: "root", color_index: 4, center: [0, 0, 0], document_count: 0, radius: 1, total_document_count: 0 }];
    for (let i = 0; i < 12; i++) cats.push({ id: 10 + i, parent_id: 1, name: `c${i}`, color_index: 4, center: [0, 0, 0], document_count: 20 - i, radius: 1, total_document_count: 20 - i });
    const l = drillLegend(cats as Galaxy["categories"], 1, "기타");
    expect(l.entries).toHaveLength(10);
    expect(new Set(l.entries.map((e) => e.colorIndex)).size).toBe(10);
    expect(l.entries[9]).toMatchObject({ key: "other", categoryId: null, count: 9 + 8 + 7 });
  });
});

describe("recolorForFocus", () => {
  it("paints stars by the child they live under and the direct ones white, leaving the outside alone", () => {
    const g = normalizeGalaxy(oldShape());
    const model = buildStarModel(g, NOW);
    const legend = drillLegend(g.categories, 1, "기타");
    const out = new Float32Array(model.colors.length);
    recolorForFocus(model, 1, legend.entries, out);
    const rgb = (i: number) => Array.from(out.slice(i * 3, i * 3 + 3));
    const near = (a: number[], b: number[]) => a.every((v, k) => Math.abs(v - b[k]) < 1e-6);
    expect(near(rgb(0), hexToRgb(DIRECT_COLOR))).toBe(true); // 연구에 바로 든 자료
    const child = hexToRgb(CATEGORY_COLORS[legend.entries[0].colorIndex]);
    expect(near(rgb(1), child) && near(rgb(3), child)).toBe(true); // 자율 지게차와 그 아래 논문
    expect(near(rgb(4), Array.from(model.colors.slice(12, 15)))).toBe(true); // 바깥(학습)은 그대로
  });
});

describe("focusSphere and the address", () => {
  it("uses the category centre and radius", () => {
    const g = normalizeGalaxy(oldShape());
    const s = focusSphere(g, 2)!;
    expect(s.center).toEqual([30, 0, 0]);
    expect(s.radius).toBe(g.categories[1].radius);
    expect(focusSphere(g, 999)).toBeNull();
  });

  it("reads and writes ?category= without touching the other parameters", () => {
    expect(parseCategoryParam("?category=12&q=a")).toBe(12);
    expect(parseCategoryParam("?category=abc")).toBeNull();
    expect(parseCategoryParam("?category=-3")).toBeNull();
    expect(parseCategoryParam("")).toBeNull();
    expect(withCategoryParam("?q=a", 5)).toBe("?q=a&category=5");
    expect(withCategoryParam("?q=a&category=5", null)).toBe("?q=a");
    expect(withCategoryParam("?category=5", null)).toBe("");
  });
});

describe("fake galaxy has several levels to drill into", () => {
  it("has categories three levels deep with stars around them, and server-like radius/totals", () => {
    const g = generateFakeGalaxy(600);
    const byId = new Map(g.categories.map((c) => [c.id, c]));
    const depth = (id: number): number => {
      const c = byId.get(id)!;
      return c.parent_id === null ? 1 : 1 + depth(c.parent_id);
    };
    expect(Math.max(...g.categories.map((c) => depth(c.id)))).toBeGreaterThanOrEqual(3);
    for (const c of g.categories) {
      expect(c.radius).toBeGreaterThan(0);
      if (c.parent_id !== null) {
        const p = byId.get(c.parent_id)!;
        const d = Math.hypot(c.center[0] - p.center[0], c.center[2] - p.center[2]);
        expect(d + c.radius).toBeLessThanOrEqual(p.radius + 1e-6);
      }
    }
    const top = g.categories.filter((c) => c.parent_id === null);
    expect(top.reduce((s, c) => s + c.total_document_count, 0)).toBe(g.stars.filter((s) => !s.pending).length);
  });
});
