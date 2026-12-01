import { describe, expect, it } from "vitest";
import { buildLegend, labelLevel, selectLabels, truncateTitle } from "../../src/galaxy/core/labels";
import type { GalaxyCategory } from "../../src/galaxy/core/types";

const cats: GalaxyCategory[] = [
  { id: 1, parent_id: null, name: "마케팅", color_index: 0, center: [0, 0, 0], document_count: 5, radius: 1, total_document_count: 5 },
  { id: 2, parent_id: 1, name: "브랜드", color_index: 0, center: [0, 0, 0], document_count: 3, radius: 1, total_document_count: 3 },
  { id: 3, parent_id: null, name: "천문학", color_index: 1, center: [0, 0, 0], document_count: 4, radius: 1, total_document_count: 4 },
];
const view = { width: 1000, height: 600 };
const catScreen = new Float32Array([200, 200, 1, 210, 205, 1, 700, 300, 1]);
const starScreen = new Float32Array([500, 300, 1, 520, 400, 1, 900, 500, 1]);
const stars = [
  { document_id: 1, title: "첫째 별" },
  { document_id: 2, title: "둘째 별" },
  { document_id: 3, title: "셋째 별" },
];

describe("labelLevel", () => {
  it("far / mid / near by camera distance ratio", () => {
    expect(labelLevel(1)).toBe("far");
    expect(labelLevel(0.6)).toBe("far");
    expect(labelLevel(0.4)).toBe("mid");
    expect(labelLevel(0.1)).toBe("near");
  });
});

describe("truncateTitle", () => {
  it("keeps short titles and cuts at 24 chars with an ellipsis", () => {
    expect(truncateTitle("짧은 제목")).toBe("짧은 제목");
    expect(truncateTitle("가".repeat(40))).toBe("가".repeat(24) + "…");
  });
});

describe("selectLabels inside a focused category (FR118)", () => {
  it("labels the focus's children with their totals, clickable by id, and every star title of a small cluster", () => {
    const scope = { categoryIds: new Set([2]), counts: new Map([[2, 9]]), starIndices: [0, 2] };
    const l = selectLabels({ level: "near", scope, categories: cats, catScreen, stars, starScreen, view, selected: -1 });
    const catLabels = l.filter((x) => x.kind === "category");
    expect(catLabels.map((x) => [x.text, x.categoryId])).toEqual([["브랜드 · 9", 2]]);
    // 별 제목은 초점 안의 별만(가까운 바깥 별은 섞지 않는다)
    expect(l.filter((x) => x.kind === "star").map((x) => x.text).sort()).toEqual(["셋째 별", "첫째 별"]);
  });
});

describe("selectLabels", () => {
  it("far: only top-level names with their total count", () => {
    const l = selectLabels({ level: "far", categories: cats, catScreen, stars, starScreen, view, selected: -1 });
    expect(l.map((x) => x.text)).toEqual(expect.arrayContaining(["마케팅 · 8", "천문학 · 4"]));
    expect(l.some((x) => x.text.startsWith("브랜드"))).toBe(false);
    expect(l.every((x) => x.kind === "category")).toBe(true);
  });

  it("mid: sub-category names appear", () => {
    const apart = new Float32Array([200, 200, 1, 200, 400, 1, 700, 300, 1]);
    const l = selectLabels({ level: "mid", categories: cats, catScreen: apart, stars, starScreen, view, selected: -1 });
    expect(l.some((x) => x.text.startsWith("브랜드"))).toBe(true);
  });

  it("near: star titles appear, capped, nearest to the screen centre first", () => {
    const l = selectLabels({ level: "near", categories: cats, catScreen, stars, starScreen, view, selected: -1, maxStarLabels: 2 });
    const titles = l.filter((x) => x.kind === "star").map((x) => x.text);
    expect(titles).toHaveLength(2);
    expect(titles).toContain("첫째 별");
  });

  it("never exceeds the total cap", () => {
    const many = Array.from({ length: 200 }, (_, i) => ({ document_id: i, title: `별 ${i}` }));
    const sc = new Float32Array(200 * 3);
    for (let i = 0; i < 200; i++) {
      sc[i * 3] = (i % 20) * 50;
      sc[i * 3 + 1] = Math.floor(i / 20) * 50;
      sc[i * 3 + 2] = 1;
    }
    const l = selectLabels({ level: "near", categories: cats, catScreen, stars: many, starScreen: sc, view, selected: -1, maxStarLabels: 100, maxLabels: 12 });
    expect(l.length).toBeLessThanOrEqual(12);
  });

  it("hides overlapping labels, keeping the higher priority one", () => {
    const sc = new Float32Array([200, 200, 1, 202, 201, 1, 700, 300, 1]);
    const l = selectLabels({ level: "mid", categories: cats, catScreen: sc, stars, starScreen, view, selected: -1 });
    const near = l.filter((x) => Math.abs(x.x - 200) < 20 && Math.abs(x.y - 200) < 20);
    expect(near).toHaveLength(1);
    expect(near[0].text.startsWith("마케팅")).toBe(true);
  });

  it("skips off-screen and behind-camera points", () => {
    const sc = new Float32Array([-500, 200, 1, 210, 205, -1, 700, 300, 1]);
    const l = selectLabels({ level: "far", categories: cats, catScreen: sc, stars, starScreen, view, selected: -1 });
    expect(l.map((x) => x.text)).toEqual(["천문학 · 4"]);
  });

  it("always labels the selected star, whatever the level", () => {
    const l = selectLabels({ level: "far", categories: cats, catScreen, stars, starScreen, view, selected: 2 });
    const sel = l.find((x) => x.kind === "star");
    expect(sel?.text).toBe("셋째 별");
    expect(sel?.selected).toBe(true);
  });
});

describe("buildLegend", () => {
  it("lists top-level categories by size with totals and descendant ids", () => {
    const lg = buildLegend(cats, "기타");
    expect(lg.map((e) => e.name)).toEqual(["마케팅", "천문학"]);
    expect(lg[0].count).toBe(8);
    expect([...lg[0].categoryIds].sort()).toEqual([1, 2]);
    expect(lg[0].colorIndex).toBe(0);
  });

  it("groups beyond ten into the biggest nine plus the other entry", () => {
    const many: GalaxyCategory[] = Array.from({ length: 13 }, (_, i) => ({
      id: i + 1,
      parent_id: null,
      name: `c${i}`,
      color_index: i,
      center: [0, 0, 0],
      document_count: 100 - i,
      radius: 1,
      total_document_count: 100 - i,
    }));
    const lg = buildLegend(many, "기타");
    expect(lg).toHaveLength(10);
    expect(lg[9].name).toBe("기타");
    expect(lg[9].categoryIds.size).toBe(4);
    expect(lg[9].colorIndex).toBe(9);
  });
});
