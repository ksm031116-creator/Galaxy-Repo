import { describe, expect, it } from "vitest";
import type { YggTree } from "../../src/shared/api/types";
import { createDemoTree } from "../../src/yggdrasil/core/demo";
import { CROWN, FAN_HALF, hash01, layoutTree, MAX_ROOTS, MIN_RING, NODE_STEP, rootCount, type LaidBranch, type Pt, type TreeLayout } from "../../src/yggdrasil/core/layout";
import { nodeScreenPx } from "../../src/yggdrasil/core/nodeStyle";
import { fitView, labelLevels, MIN_ZOOM, toScreen, toWorld, zoomAt } from "../../src/yggdrasil/core/view";
import { doc, tree } from "./helpers";

/** CROWN 에서 본 각도(위쪽 0, 오른쪽 +) */
const angleOf = (p: Pt) => Math.atan2(p.x - CROWN.x, CROWN.y - p.y);
const MIN_NODE_GAP = 12;

/**
 * 실제 자료처럼 한 큰 가지에 자료가 몰린 나무(첫 큰 가지에 절반 넘게). 변경 수는 1~40개가 섞이고, 자료 1은 늘 40개.
 */
function mixedTree(cats: number, docs: number): YggTree {
  const list = Array.from({ length: cats }, (_, i) => ({ id: i + 1, docs: [] as number[] }));
  for (let d = 1; d <= docs; d++) {
    const c = hash01(d, 3) < 0.55 ? 0 : Math.floor(hash01(d, 4) * cats);
    list[Math.min(cats - 1, c)].docs.push(d);
  }
  const t = tree(list);
  for (const b of t.branches) b.documents = b.documents.map((x) => doc(x.document.id, x.document.id === 1 ? 40 : 1 + Math.floor(hash01(x.document.id, 5) * 40)));
  return t;
}

const CASES: Array<[number, number]> = [
  [2, 30],
  [2, 100],
  [2, 200],
  [6, 30],
  [6, 100],
  [6, 200],
  [11, 30],
  [11, 100],
  [11, 200],
];

/** 서로 다른 자료의 마디 사이 가장 가까운 거리(x 로 정렬해 훑는다) */
function closestForeignNodes(l: TreeLayout): number {
  const pts = l.branches.flatMap((b) => b.nodes.map((n) => ({ x: n.x, y: n.y, doc: b.documentId }))).sort((a, b) => a.x - b.x);
  let best = Infinity;
  for (let i = 0; i < pts.length; i++) {
    for (let j = i + 1; j < pts.length && pts[j].x - pts[i].x < best; j++) {
      if (pts[j].doc === pts[i].doc) continue;
      best = Math.min(best, Math.hypot(pts[j].x - pts[i].x, pts[j].y - pts[i].y));
    }
  }
  return best;
}

/** 두 선분이 끝점이 아닌 곳에서 엇갈리는가 */
function properCross(a: Pt, b: Pt, c: Pt, d: Pt): boolean {
  const o = (p: Pt, q: Pt, r: Pt) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
  const d1 = o(c, d, a);
  const d2 = o(c, d, b);
  const d3 = o(a, b, c);
  const d4 = o(a, b, d);
  const eps = 1e-6;
  return ((d1 > eps && d2 < -eps) || (d1 < -eps && d2 > eps)) && ((d3 > eps && d4 < -eps) || (d3 < -eps && d4 > eps));
}

/** 마디 구간: 첫 마디에서 가지 끝까지 */
const nodeSpan = (b: LaidBranch): [Pt, Pt] => [b.nodes[0], b.path[b.path.length - 1]];

describe("layoutTree: 가지가 겹치지 않는 부채꼴", () => {
  it.each(CASES)("큰 가지 %i개·자료 %i개: 서로 다른 자료의 마디는 12px 이상 떨어져 있다", (cats, docs) => {
    const l = layoutTree(mixedTree(cats, docs));
    expect(l.branches).toHaveLength(docs);
    expect(closestForeignNodes(l)).toBeGreaterThanOrEqual(MIN_NODE_GAP);
  });

  it.each(CASES)("큰 가지 %i개·자료 %i개: 자료 가지의 마디 구간끼리 엇갈리지 않는다", (cats, docs) => {
    const l = layoutTree(mixedTree(cats, docs));
    const spans = l.branches.map(nodeSpan);
    for (let i = 0; i < spans.length; i++)
      for (let j = i + 1; j < spans.length; j++) expect(properCross(spans[i][0], spans[i][1], spans[j][0], spans[j][1]), `${l.branches[i].documentId} × ${l.branches[j].documentId}`).toBe(false);
  });

  it.each([2, 6, 11])("큰 가지 %i개·자료 30개: 가지 전체(곡선 포함)끼리도 엇갈리지 않는다", (cats) => {
    const l = layoutTree(mixedTree(cats, 30));
    const segs = l.branches.map((b) => b.path.slice(1).map((p, i) => [b.path[i], p] as [Pt, Pt]));
    for (let i = 0; i < segs.length; i++)
      for (let j = i + 1; j < segs.length; j++)
        for (const [a, b] of segs[i]) for (const [c, d] of segs[j]) if (properCross(a, b, c, d)) throw new Error(`자료 ${l.branches[i].documentId}와 ${l.branches[j].documentId}의 가지가 엇갈린다`);
  });

  it.each(CASES)("큰 가지 %i개·자료 %i개: 어떤 가지·마디도 줄기가 갈라지는 자리(CROWN)보다 아래로 내려가지 않는다", (cats, docs) => {
    const l = layoutTree(mixedTree(cats, docs));
    for (const b of l.boughs) for (const p of b.path.slice(1)) expect(p.y, `큰 가지 ${b.categoryId}`).toBeLessThan(CROWN.y);
    for (const br of l.branches) {
      for (const p of br.path) expect(p.y, `자료 가지 ${br.documentId}`).toBeLessThan(CROWN.y);
      for (const n of br.nodes) expect(n.y, `자료 ${br.documentId}의 마디`).toBeLessThan(CROWN.y);
    }
  });

  it.each(CASES)("큰 가지 %i개·자료 %i개: 모든 자료 가지가 자기 큰 가지 구역 안에 있고, 부채꼴은 위쪽 ±85° 안이다", (cats, docs) => {
    const l = layoutTree(mixedTree(cats, docs));
    expect(FAN_HALF).toBeLessThanOrEqual((85 * Math.PI) / 180 + 1e-9);
    for (const br of l.branches) {
      const b = l.boughs.find((x) => x.categoryId === br.categoryId)!;
      expect(b.sectorStart).toBeGreaterThanOrEqual(-FAN_HALF - 1e-9);
      expect(b.sectorEnd).toBeLessThanOrEqual(FAN_HALF + 1e-9);
      for (const p of [...br.path, ...br.nodes]) {
        const a = angleOf(p);
        expect(a, `자료 ${br.documentId}`).toBeGreaterThanOrEqual(b.sectorStart - 1e-9);
        expect(a, `자료 ${br.documentId}`).toBeLessThanOrEqual(b.sectorEnd + 1e-9);
      }
    }
    // 구역끼리는 겹치지 않고 사이에 틈이 있다
    for (let i = 1; i < l.boughs.length; i++) expect(l.boughs[i].sectorStart).toBeGreaterThan(l.boughs[i - 1].sectorEnd);
  });

  it("구역 폭은 자료 수에 비례하되, 자료가 적은 큰 가지도 최소 몫을 받는다", () => {
    const l = layoutTree(tree([{ id: 1, docs: Array.from({ length: 100 }, (_, i) => i + 1) }, { id: 2, docs: [500] }, { id: 3, docs: Array.from({ length: 20 }, (_, i) => 600 + i) }]));
    const w = l.boughs.map((b) => b.sectorEnd - b.sectorStart);
    expect(w[0]).toBeGreaterThan(w[2] * 3);
    expect(w[2]).toBeGreaterThan(w[1]);
    // 자료 1개짜리도 자료 100개짜리 칸 하나보다 넓다
    expect(w[1]).toBeGreaterThan((w[0] / 100) * 1.5);
  });

  it("자료가 많을수록 고리 반지름이 커져 마디 간격을 지킨다", () => {
    const small = layoutTree(mixedTree(2, 30));
    const big = layoutTree(mixedTree(2, 200));
    expect(small.ring).toBeGreaterThanOrEqual(MIN_RING);
    expect(big.ring).toBeGreaterThan(small.ring);
  });

  it("is deterministic: the same input gives the same picture", () => {
    const t = mixedTree(6, 100);
    expect(layoutTree(t)).toEqual(layoutTree(structuredClone(t)));
  });

  it("puts nodes in commit order on a straight ray outwards, newest at the tip", () => {
    const l = layoutTree(tree([{ id: 1, docs: [1], commits: 6 }]));
    const b = l.branches[0];
    expect(b.nodes.map((n) => n.commit.seq)).toEqual([1, 2, 3, 4, 5, 6]);
    b.nodes.forEach((n, i) => expect(n.s - b.nodes[0].s).toBeCloseTo(i * NODE_STEP, 9));
    expect(b.length).toBeGreaterThan(b.nodes[5].s);
    // 마디는 CROWN 에서 뻗는 곧은 방사선 위에 있다: 각도가 모두 같고, 바깥일수록 멀다
    const a0 = angleOf(b.nodes[0]);
    for (const n of b.nodes) expect(angleOf(n)).toBeCloseTo(a0, 9);
    const r = b.nodes.map((n) => Math.hypot(n.x - CROWN.x, n.y - CROWN.y));
    for (let i = 1; i < r.length; i++) expect(r[i] - r[i - 1]).toBeCloseTo(NODE_STEP, 6);
    expect(r[0]).toBeGreaterThan(l.ring);
  });

  it("adding a commit only adds a node at the tip; existing nodes do not move", () => {
    const base = mixedTree(6, 100);
    const before = layoutTree(base);
    const t2 = structuredClone(base);
    const branch = t2.branches.find((b) => b.documents.some((d) => d.document.id === 7))!;
    const i = branch.documents.findIndex((d) => d.document.id === 7);
    branch.documents[i] = doc(7, branch.documents[i].total_commits + 1);
    const after = layoutTree(t2);
    const b0 = before.branches.find((b) => b.documentId === 7)!;
    const b1 = after.branches.find((b) => b.documentId === 7)!;
    expect(b1.nodes).toHaveLength(b0.nodes.length + 1);
    b0.nodes.forEach((n, k) => {
      expect(b1.nodes[k].x).toBeCloseTo(n.x, 9);
      expect(b1.nodes[k].y).toBeCloseTo(n.y, 9);
    });
    // 다른 자료와 큰 가지는 그대로
    for (const b of before.branches) if (b.documentId !== 7) expect(after.branches.find((x) => x.documentId === b.documentId)).toEqual(b);
    expect(after.boughs).toEqual(before.boughs);
  });

  it("adding a document re-divides the slots but keeps the order (document id) and the category of every branch", () => {
    const before = layoutTree(tree([{ id: 1, docs: [1, 2, 3] }, { id: 2, docs: [4] }]));
    const after = layoutTree(tree([{ id: 1, docs: [1, 2, 3, 9] }, { id: 2, docs: [4] }]));
    expect(after.branches).toHaveLength(before.branches.length + 1);
    expect(after.boughs.map((b) => b.categoryId)).toEqual(before.boughs.map((b) => b.categoryId));
    for (const b of before.branches) expect(after.branches.find((x) => x.documentId === b.documentId)!.categoryId).toBe(b.categoryId);
    const order = after.branches.filter((b) => b.categoryId === 1).sort((x, y) => angleOf(x.nodes[0]) - angleOf(y.nodes[0]));
    expect(order.map((b) => b.documentId)).toEqual([1, 2, 3, 9]);
  });

  it("gives each top-level category its own, non-overlapping sector with a bough inside it", () => {
    const l = layoutTree(tree([{ id: 1, docs: [1] }, { id: 2, docs: [2] }, { id: 5, docs: [3] }, { id: 9, docs: [4] }]));
    expect(l.boughs).toHaveLength(4);
    for (let i = 0; i < l.boughs.length; i++) {
      const b = l.boughs[i];
      expect(b.angle).toBeGreaterThan(b.sectorStart);
      expect(b.angle).toBeLessThan(b.sectorEnd);
      if (i > 0) expect(b.sectorStart).toBeGreaterThanOrEqual(l.boughs[i - 1].sectorEnd - 1e-9);
    }
    expect(l.boughs.map((b) => b.categoryId)).toEqual([1, 2, 5, 9]);
  });

  it("큰 가지가 많아도 양 끝 가지가 줄기가 갈라지는 자리 아래로 처지지 않는다", () => {
    // 화면 y 는 아래가 +. 부채꼴이 너무 벌어져 양 끝 가지가 아래를 향하던 문제(소유자 지적 12-01).
    for (const n of [2, 4, 6, 8, 12]) {
      const l = layoutTree(tree(Array.from({ length: n }, (_, i) => ({ id: i + 1, docs: [i + 1] }))));
      for (const b of l.boughs) {
        expect(b.tip.y, `가지 ${n}개 중 ${b.categoryId}번의 끝`).toBeLessThan(CROWN.y - 15);
        for (const pt of b.path.slice(1)) expect(pt.y, `가지 ${n}개 중 ${b.categoryId}번`).toBeLessThan(CROWN.y);
      }
      for (const br of l.branches) for (const pt of br.path) expect(pt.y, `자료 가지 ${br.documentId}`).toBeLessThan(CROWN.y);
    }
  });

  it("변경이 많은 긴 자료 가지도 바깥으로 갈수록 계속 위로 오르고 아래로 처지지 않는다", () => {
    // 가장 바깥 큰 가지 둘에 변경 40개짜리 자료가 30개씩 있을 때
    const ids = (from: number) => Array.from({ length: 30 }, (_, i) => from + i);
    const cats = Array.from({ length: 11 }, (_, i) => ({ id: i + 1, docs: i === 0 ? ids(100) : i === 10 ? ids(200) : [i + 1], commits: i === 0 || i === 10 ? 40 : 2 }));
    const l = layoutTree(tree(cats));
    const long = l.branches.filter((b) => b.documentId >= 100);
    expect(long).toHaveLength(60);
    for (const br of long) {
      expect(br.nodes).toHaveLength(40);
      for (let i = 1; i < br.nodes.length; i++) expect(br.nodes[i].y, `자료 ${br.documentId}의 ${i + 1}번째 마디`).toBeLessThan(br.nodes[i - 1].y);
      expect(Math.abs(angleOf(br.nodes[39]))).toBeLessThanOrEqual(FAN_HALF + 1e-9);
    }
  });

  it("가장 바깥 큰 가지도 수평보다 위를 향한다", () => {
    const l = layoutTree(tree(Array.from({ length: 8 }, (_, i) => ({ id: i + 1, docs: [i + 1] }))));
    for (const b of [l.boughs[0], l.boughs[l.boughs.length - 1]]) {
      expect(Math.abs(b.angle)).toBeLessThan(FAN_HALF);
      expect(b.tip.y).toBeLessThan(CROWN.y);
    }
  });

  it("장식 곁가지는 마디 구간을 가리지 않는다", () => {
    const l = layoutTree(mixedTree(6, 100));
    for (const b of l.branches)
      for (const tw of b.twigs) for (const p of tw) expect(Math.hypot(p.x - CROWN.x, p.y - CROWN.y)).toBeLessThan(l.ring);
  });

  it("grows root strands with the object count, capped at 24", () => {
    expect(rootCount(0)).toBeLessThan(rootCount(100));
    expect(rootCount(100000)).toBe(MAX_ROOTS);
    const small = layoutTree(tree([{ id: 1, docs: [1] }], 4));
    const big = layoutTree(tree([{ id: 1, docs: [1] }], 5000));
    expect(big.roots.length).toBe(24);
    expect(small.roots.length).toBeLessThan(big.roots.length);
    expect(small.ringRadii.length).toBeGreaterThanOrEqual(6);
    expect(small.ringRadii.length).toBeLessThanOrEqual(8);
  });

  it("handles an empty tree", () => {
    const l = layoutTree({ ...tree([]), branches: [] });
    expect(l.branches).toEqual([]);
    expect(l.trunk.length).toBeGreaterThan(1);
  });

  it("lays out the 200-branch / ~3000-node demo", () => {
    const l = layoutTree(createDemoTree(200));
    expect(l.branches).toHaveLength(200);
    expect(l.nodeCount).toBeGreaterThan(2500);
    expect(l.nodeCount).toBeLessThan(3500);
    expect(closestForeignNodes(l)).toBeGreaterThanOrEqual(MIN_NODE_GAP);
  });
});

describe("view math", () => {
  it("fits the tree into the canvas and round-trips points", () => {
    const l = layoutTree(tree([{ id: 1, docs: [1, 2] }]));
    const v = fitView(l.bounds, 800, 600);
    const p = { x: 12, y: -40 };
    const back = toWorld(v, toScreen(v, p));
    expect(back.x).toBeCloseTo(p.x);
    expect(back.y).toBeCloseTo(p.y);
  });

  it("zooms around the cursor and keeps that point still", () => {
    const v = { k: 1, tx: 0, ty: 0 };
    const z = zoomAt(v, 2, 100, 50);
    expect(toWorld(z, { x: 100, y: 50 })).toEqual({ x: 100, y: 50 });
    expect(zoomAt(v, 1000, 0, 0).k).toBeLessThanOrEqual(8);
    expect(zoomAt(v, 0.0001, 0, 0).k).toBeGreaterThanOrEqual(0.15);
  });

  it("전체 보기: 자료 200개 나무도 화면에 다 들어오고, 마디는 점 하나(2px 이하)로 뭉개지지 않는다", () => {
    const l = layoutTree(mixedTree(2, 200));
    const v = fitView(l.bounds, 1280, 720);
    expect(v.k).toBeGreaterThan(MIN_ZOOM); // 최소 배율에 걸려 잘리지 않았다
    for (const size of [6, 7, 10]) expect(nodeScreenPx(size, v.k)).toBeGreaterThanOrEqual(3);
    expect(nodeScreenPx(6, MIN_ZOOM)).toBeGreaterThanOrEqual(3);
    // 크게 확대하면 지금처럼 커진다
    expect(nodeScreenPx(10, 4)).toBeGreaterThan(nodeScreenPx(10, 1));
  });

  it("이름표가 화면에서 겹치면 번갈아 높낮이를 준다", () => {
    expect(labelLevels([0, 300, 600], 90)).toEqual([0, 0, 0]);
    const lv = labelLevels([0, 40, 80, 400], 90);
    expect(lv[1]).not.toBe(lv[0]);
    expect(lv[2]).not.toBe(lv[1]);
    expect(lv[3]).toBe(0);
  });
});
