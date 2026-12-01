import { describe, expect, it } from "vitest";
import type { Category, YggTree } from "../../src/shared/api/types";
import { topColorIndex } from "../../src/yggdrasil/core/categoryOptions";
import { hash01, layoutTree, type Pt } from "../../src/yggdrasil/core/layout";
import { fitView, placeBoughLabels, toScreen, type LabelSpot, type View } from "../../src/yggdrasil/core/view";
import { doc, tree } from "./helpers";

/** 가지 확대 화면용 가짜 나무: 곁가지 cats 개(첫 곁가지에 몰림), 절반쯤은 한 단계 더 아래 카테고리, 변경 lo~40개 */
function branchTree(cats: number, docs: number, lo = 1): YggTree {
  const list = Array.from({ length: cats }, (_, i) => ({ id: i + 1, docs: [] as number[] }));
  for (let d = 1; d <= docs; d++) {
    const c = hash01(d, 3) < 0.55 ? 0 : Math.floor(hash01(d, 4) * cats);
    list[Math.min(cats - 1, c)].docs.push(d);
  }
  const t = tree(list);
  t.branches.forEach((b, i) => (b.category.name = ["논문", "코드", "회의록 모음", "Survey", "Archive and old notes", "Meetings"][i % 6] + (i >= 6 ? ` ${i}` : "")));
  for (const b of t.branches)
    b.documents = b.documents.map((x) => {
      const id = x.document.id;
      const r = hash01(id, 6);
      return doc(id, lo + Math.floor(hash01(id, 5) * (41 - lo)), ["Top", b.category.name, ...(r < 0.5 ? [] : ["Sub"])]);
    });
  return t;
}

/** 실제 나무 칸의 크기 */
const W = 1122;
const H = 560;
const CASES: Array<[number, number, number]> = [
  [1, 12, 1],
  [1, 30, 1],
  [2, 80, 6],
  [3, 80, 6],
  [4, 80, 1],
  [5, 80, 1],
  [11, 60, 1],
];

const inside = (p: Pt, s: LabelSpot) => Math.abs(p.x - s.x) < s.w / 2 && Math.abs(p.y - s.y) < s.h / 2;

function distSeg(p: Pt, a: Pt, b: Pt): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len2 = dx * dx + dy * dy;
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2));
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
}

/** 이름표 네모에서 선까지의 가장 가까운 거리(네모 가장자리 기준, 대략: 가운데 거리 - 네모 반지름) */
function boxToPath(s: LabelSpot, path: Pt[]): number {
  let best = Infinity;
  for (let i = 1; i < path.length; i++) {
    // 네모 둘레 위 여러 점에서 잰다
    for (const [fx, fy] of [[0, 0], [-0.5, 0], [0.5, 0], [0, -0.5], [0, 0.5], [-0.5, -0.5], [0.5, 0.5], [-0.5, 0.5], [0.5, -0.5]])
      best = Math.min(best, distSeg({ x: s.x + fx * s.w, y: s.y + fy * s.h }, path[i - 1], path[i]));
  }
  return best;
}

function spots(cats: number, docs: number, lo: number): { spots: LabelSpot[]; v: View; l: ReturnType<typeof layoutTree> } {
  const l = layoutTree(branchTree(cats, docs, lo));
  const v = fitView(l.bounds, W, H);
  return { spots: placeBoughLabels(l, v), v, l };
}

describe("곁가지 이름표 자리: 자기 곁가지 옆, 겹치지 않고 마디를 가리지 않는다", () => {
  it.each(CASES)("곁가지 %i개·자료 %i개(변경 %i~40개): 이름표끼리 겹치지 않는다", (cats, docs, lo) => {
    const { spots: s, l } = spots(cats, docs, lo);
    expect(s).toHaveLength(l.boughs.length);
    expect(l.boughs.length).toBeGreaterThan(Math.min(cats, 3) - 1);
    for (let i = 0; i < s.length; i++)
      for (let j = i + 1; j < s.length; j++) {
        const apart = Math.abs(s[i].x - s[j].x) >= (s[i].w + s[j].w) / 2 || Math.abs(s[i].y - s[j].y) >= (s[i].h + s[j].h) / 2;
        expect(apart, `${i}와 ${j}`).toBe(true);
      }
  });

  it.each(CASES)("곁가지 %i개·자료 %i개(변경 %i~40개): 이름표 네모 안에 마디가 없다", (cats, docs, lo) => {
    const { spots: s, v, l } = spots(cats, docs, lo);
    const hidden: string[] = [];
    for (const b of l.branches)
      for (const n of b.nodes) {
        const p = toScreen(v, n);
        for (const [i, sp] of s.entries()) if (inside(p, sp)) hidden.push(`${l.boughs[i].name}→자료 ${b.documentId}`);
      }
    // 곁가지 11개는 전체 보기 배율(0.18)에서 마디 간격이 3px 남짓이라 60px 안에 빈자리가 없는 이름표가 있다.
    // 그때는 마디를 가장 적게 가리는 자리를 고른다(모두 합쳐 8개 이하). 나머지 모양은 하나도 가리지 않는다.
    if (cats >= 11) expect(hidden.length, hidden.join(", ")).toBeLessThanOrEqual(8);
    else expect(hidden, "이름표가 마디를 가린다").toEqual([]);
  });

  it.each(CASES)("곁가지 %i개·자료 %i개(변경 %i~40개): 이름표는 자기 곁가지의 큰 가지에서 60px 안이고, 갈림 자리·원가지 위에 놓이지 않는다", (cats, docs, lo) => {
    const { spots: s, v, l } = spots(cats, docs, lo);
    const trunk = l.trunk.map((p) => toScreen(v, p));
    l.boughs.forEach((b, i) => {
      const path = b.path.map((p) => toScreen(v, p));
      expect(boxToPath(s[i], path), b.name).toBeLessThanOrEqual(60);
      // 앵커는 자기 큰 가지 위에 있다
      expect(Math.min(...path.slice(1).map((q, k) => distSeg({ x: s[i].ax, y: s[i].ay }, path[k], q)))).toBeLessThan(1e-6);
      // 갈림 자리(모든 곁가지가 붙는 자리)를 가리지 않는다
      for (const o of l.boughs) expect(inside(toScreen(v, o.path[0]), s[i]), `${b.name} 이 갈림을 가린다`).toBe(false);
      // 원가지 선과 겹치지 않는다
      for (let k = 1; k < trunk.length; k++) expect(distSeg({ x: s[i].x, y: s[i].y }, trunk[k - 1], trunk[k]), `${b.name} 이 원가지 위`).toBeGreaterThan(Math.min(s[i].w, s[i].h) / 2);
    });
  });

  it("가지에서 16px 넘게 떨어진 이름표만 가는 연결선을 긋는다", () => {
    for (const [cats, docs, lo] of CASES) {
      const { spots: s } = spots(cats, docs, lo);
      for (const sp of s) {
        const gap = Math.max(0, Math.abs(sp.x - sp.ax) - sp.w / 2, Math.abs(sp.y - sp.ay) - sp.h / 2);
        expect(sp.line).toBe(gap > 16);
      }
    }
  });

  it("곁가지가 하나여도 이름표가 원가지 밑동(화면 맨 아래)에 떨어지지 않는다", () => {
    const { spots: s, v } = spots(1, 12, 1);
    expect(s[0].y).toBeLessThan(toScreen(v, { x: 0, y: 0 }).y - 60);
  });

  it("화면 구석 카드(범례·저장 공간)가 덮는 자리는 피한다", () => {
    const { spots: free, v, l } = spots(3, 80, 6);
    // 첫 이름표가 놓인 자리를 카드가 덮는다고 하면, 그 이름표는 카드 밖으로 옮겨 간다
    const card = { x: free[0].x, y: free[0].y, w: 200, h: 120 };
    const moved = placeBoughLabels(l, v, [card]);
    for (const s of moved) {
      const apart = Math.abs(s.x - card.x) >= (s.w + card.w) / 2 || Math.abs(s.y - card.y) >= (s.h + card.h) / 2;
      expect(apart).toBe(true);
    }
  });

  it("is deterministic and follows zoom/pan", () => {
    const l = layoutTree(branchTree(4, 80));
    const v = fitView(l.bounds, W, H);
    expect(placeBoughLabels(l, v)).toEqual(placeBoughLabels(l, { ...v }));
    const moved = placeBoughLabels(l, { ...v, tx: v.tx + 100 });
    const a = placeBoughLabels(l, v);
    moved.forEach((m, i) => expect(m.ax).toBeCloseTo(a[i].ax + 100, 6));
  });
});

describe("원가지 밑동", () => {
  it("화면 아래로 갈수록 넓어진다(밑동 플레어), 그래도 위로 가며 가늘어지는 규칙은 그대로", () => {
    const l = layoutTree(branchTree(3, 30));
    const below = l.trunk.filter((p) => p.y > 0);
    expect(below.length).toBeGreaterThanOrEqual(3);
    const base = l.trunkWidths[l.trunk.findIndex((p) => p.y === 0)];
    expect(l.trunkWidths[0]).toBeGreaterThan(base * 1.5);
    for (let i = 1; i < l.trunkWidths.length; i++) expect(l.trunkWidths[i]).toBeLessThanOrEqual(l.trunkWidths[i - 1] + 1e-9);
  });
});

describe("확대 화면의 색: 고른 카테고리의 맨 위 조상 색", () => {
  const cat = (id: number, parent: number | null, color: number): Category => ({ id, parent_id: parent, name: `C${id}`, description: null, depth: 1, color_index: color, document_count: 1, is_new: false, is_uncategorized: false });
  const items = [cat(1, null, 3), cat(2, 1, 7), cat(3, 2, 0), cat(4, null, 9)];
  it("아래 카테고리를 골라도 맨 위 조상의 color_index 를 쓴다", () => {
    expect(topColorIndex(items, 3)).toBe(3);
    expect(topColorIndex(items, 1)).toBe(3);
    expect(topColorIndex(items, 4)).toBe(9);
  });
  it("모르는 카테고리나 고르지 않았으면 null", () => {
    expect(topColorIndex(items, 99)).toBeNull();
    expect(topColorIndex(items, null)).toBeNull();
  });
  it("부모 고리가 돌아도 멈춘다", () => {
    expect(topColorIndex([cat(5, 6, 1), cat(6, 5, 2)], 5)).not.toBeUndefined();
  });
});
