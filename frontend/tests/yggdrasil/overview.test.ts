// 첫 화면 "예쁜 나무 한 그루"의 순수 계산(layoutOverview). 카테고리 이름은 지어낸 것이다.
import { describe, expect, it } from "vitest";
import type { YggOverviewCategory } from "../../src/shared/api/types";
import { layoutOverview, type OverviewLayout } from "../../src/yggdrasil/core/overviewTree";

const BOX = { width: 1000, height: 560 };

/** 맨 위 카테고리 tops 개, 각각 아래 카테고리 subs 개(손자 카테고리는 grand 개씩). commits 는 id 로 정한다. */
function cats(tops: number, subs: number, grand = 0, commits = (id: number) => 3 + ((id * 37) % 400)): YggOverviewCategory[] {
  const out: YggOverviewCategory[] = [];
  let id = 1;
  for (let t = 0; t < tops; t++) {
    const top = id++;
    out.push({ id: top, parent_id: null, name: `Grove ${t + 1}`, color_index: t, documents: 10, commits: commits(top) });
    for (let s = 0; s < subs; s++) {
      const sub = id++;
      out.push({ id: sub, parent_id: top, name: `Leafy topic ${t + 1}-${s + 1}`, color_index: t, documents: 2, commits: commits(sub) });
      for (let g = 0; g < grand; g++) out.push({ id: id++, parent_id: sub, name: `Twig ${g}`, color_index: t, documents: 1, commits: 1 });
    }
  }
  return out;
}

const overlap = (a: { x: number; y: number; w: number; h: number }, b: { x: number; y: number; w: number; h: number }) =>
  a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

function checkShape(L: OverviewLayout) {
  // 처짐 0: 모든 가지·잔가지의 끝점이 시작점보다 위
  for (const l of L.limbs) expect(l.B[1]).toBeLessThan(l.A[1]);
  for (const t of L.twigs) expect(t.e[1]).toBeLessThan(t.p[1]);
  for (const m of L.minis) expect(m.e[1]).toBeLessThan(m.p[1]);
  // 구슬끼리 겹치지 않음
  for (let i = 0; i < L.orbs.length; i++)
    for (let j = i + 1; j < L.orbs.length; j++) {
      const a = L.orbs[i];
      const b = L.orbs[j];
      expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(a.r + b.r);
    }
  // 보이는 이름표끼리 겹치지 않고 상자 안
  const shown = L.labels.filter((l) => !l.hidden);
  for (const a of shown) {
    expect(a.x).toBeGreaterThanOrEqual(0);
    expect(a.y).toBeGreaterThanOrEqual(0);
    expect(a.x + a.w).toBeLessThanOrEqual(L.width);
    expect(a.y + a.h).toBeLessThanOrEqual(L.height);
  }
  for (let i = 0; i < shown.length; i++) for (let j = i + 1; j < shown.length; j++) expect(overlap(shown[i], shown[j])).toBe(false);
}

describe("layoutOverview", () => {
  it("is deterministic: the same input gives the same tree", () => {
    const c = cats(2, 5, 2);
    expect(JSON.stringify(layoutOverview(c, BOX))).toBe(JSON.stringify(layoutOverview(c, BOX)));
  });

  it("puts one orb on every direct sub-category that has documents, and one bough per top category", () => {
    const c = cats(3, 4, 3);
    c.push({ id: 900, parent_id: 1, name: "Empty", color_index: 0, documents: 0, commits: 0 });
    c.push({ id: 901, parent_id: null, name: "Empty top", color_index: 5, documents: 0, commits: 0 });
    const L = layoutOverview(c, BOX);
    const subs = c.filter((x) => x.parent_id !== null && c.find((p) => p.id === x.parent_id)?.parent_id === null && x.documents > 0);
    expect(L.orbs.map((o) => o.id).sort((a, b) => a - b)).toEqual(subs.map((x) => x.id).sort((a, b) => a - b));
    expect(L.tops.map((t) => t.id)).toEqual(c.filter((x) => x.parent_id === null && x.documents > 0).map((x) => x.id));
    for (const t of L.tops) expect(t.bough).not.toBeNull();
    // 구슬 둘레의 작은 가지 = 손자 카테고리 수
    for (const o of L.orbs) expect(L.minis.filter((m) => m.orb === o.id)).toHaveLength(3);
  });

  it("makes a top category without sub-categories a single orb of its own", () => {
    const L = layoutOverview(cats(2, 0), BOX);
    expect(L.orbs.map((o) => o.id)).toEqual([1, 2]);
    expect(L.orbs.map((o) => o.topId)).toEqual([1, 2]);
  });

  it("draws at most 9 small branches around an orb", () => {
    const L = layoutOverview(cats(1, 1, 14), BOX);
    expect(L.minis).toHaveLength(9);
  });

  it("labels carry the commit count with thousands separators", () => {
    const L = layoutOverview(cats(1, 2, 0, (id) => (id === 1 ? 12345 : 7)), BOX);
    expect(L.labels.find((l) => l.id === 1)?.count).toBe("12,345");
    expect(L.labels.find((l) => l.id === 2)?.count).toBe("7");
    expect(L.labels.filter((l) => l.kind === "top")).toHaveLength(1);
  });

  it("gives a busier top category a thicker bough", () => {
    const c = cats(2, 2, 0, (id) => (id <= 3 ? 5000 : 3));
    const L = layoutOverview(c, BOX);
    const [busy, quiet] = L.tops;
    expect(busy.bough!.w0).toBeGreaterThan(quiet.bough!.w0);
  });

  it("widens the crown with the box but never overflows a narrow box", () => {
    const wide = layoutOverview(cats(2, 6), { width: 1400, height: 560 });
    const narrow = layoutOverview(cats(2, 6), { width: 360, height: 560 });
    expect(wide.height).toBe(620);
    expect(wide.width).toBeGreaterThan(narrow.width);
    expect(wide.width).toBeLessThanOrEqual(1100);
    expect(narrow.width).toBeGreaterThanOrEqual(680);
    const span = (L: OverviewLayout) => Math.max(...L.orbs.map((o) => o.x)) - Math.min(...L.orbs.map((o) => o.x));
    expect(span(wide)).toBeGreaterThan(span(narrow));
    for (const L of [wide, narrow]) for (const o of L.orbs) {
      expect(o.x).toBeGreaterThan(0);
      expect(o.x).toBeLessThan(L.width);
    }
  });

  it("uses the injected text measure for label widths", () => {
    const L1 = layoutOverview(cats(1, 2), BOX, () => 10);
    const L2 = layoutOverview(cats(1, 2), BOX, () => 40);
    expect(L2.labels[0].w).toBeGreaterThan(L1.labels[0].w);
  });

  it("returns an empty tree for no data or only empty categories", () => {
    expect(layoutOverview([], BOX).orbs).toEqual([]);
    expect(layoutOverview([{ id: 1, parent_id: null, name: "x", color_index: 0, documents: 0, commits: 0 }], BOX).tops).toEqual([]);
  });

  it("uses icy colours by color_index, never the galaxy palette", () => {
    const L = layoutOverview(cats(9, 1), BOX);
    expect(L.tops[0].color).toEqual([110, 236, 255]);
    expect(L.tops[1].color).toEqual([168, 178, 255]);
    expect(L.tops[8].color).toEqual(L.tops[0].color); // 8개를 돌려 쓴다
    for (const t of L.tops) expect(Math.min(...t.color)).toBeGreaterThanOrEqual(90);
  });

  for (const tops of [1, 2, 5, 12])
    for (const subs of [0, 2, 13, 30])
      it(`keeps the shape with ${tops} top categories × ${subs} sub-categories`, () => {
        const L = layoutOverview(cats(tops, subs, subs > 10 ? 2 : 0), BOX);
        expect(L.tops).toHaveLength(tops);
        expect(L.orbs).toHaveLength(tops * Math.max(1, subs));
        checkShape(L);
        // 좁은 칸에서도
        checkShape(layoutOverview(cats(tops, subs), { width: 380, height: 560 }));
      });
});
