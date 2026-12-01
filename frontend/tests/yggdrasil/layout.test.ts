import { describe, expect, it } from "vitest";
import { createDemoTree } from "../../src/yggdrasil/core/demo";
import { CROWN, layoutTree, MAX_ROOTS, NODE_START, NODE_STEP, rootCount } from "../../src/yggdrasil/core/layout";
import { fitView, toScreen, toWorld, zoomAt } from "../../src/yggdrasil/core/view";
import { doc, tree } from "./helpers";

describe("layoutTree", () => {
  it("큰 가지가 많아도 양 끝 가지가 줄기가 갈라지는 자리 아래로 처지지 않는다", () => {
    // 화면 y 는 아래가 +. 가지가 6개를 넘으면 부채꼴이 너무 벌어져 양 끝 가지가 아래를 향하던 문제(소유자 지적 12-01).
    for (const n of [2, 4, 6, 8, 12]) {
      const l = layoutTree(tree(Array.from({ length: n }, (_, i) => ({ id: i + 1, docs: [i + 1] }))));
      for (const b of l.boughs) {
        expect(b.tip.y, `가지 ${n}개 중 ${b.categoryId}번의 끝`).toBeLessThan(CROWN.y - 40);
        for (const pt of b.path.slice(1)) expect(pt.y, `가지 ${n}개 중 ${b.categoryId}번`).toBeLessThan(CROWN.y);
      }
      // 자료 가지도 갈라지는 자리보다 한참 아래로 내려가지 않는다
      for (const br of l.branches) expect(br.path[br.path.length - 1].y, `자료 가지 ${br.documentId}`).toBeLessThan(CROWN.y + 30);
    }
  });

  it("변경이 많은 긴 자료 가지는 옆으로 뻗지 않고 위로 휘어 오른다", () => {
    // 가장 바깥 큰 가지 둘에 변경 40개짜리 자료가 30개씩 있을 때: 어느 가지도 옆이나 아래로 길게 뻗지 않는다
    const ids = (from: number) => Array.from({ length: 30 }, (_, i) => from + i);
    const cats = Array.from({ length: 11 }, (_, i) => ({ id: i + 1, docs: i === 0 ? ids(100) : i === 10 ? ids(200) : [i + 1], commits: i === 0 || i === 10 ? 40 : 2 }));
    const l = layoutTree(tree(cats));
    const long = l.branches.filter((b) => b.documentId >= 100);
    expect(long).toHaveLength(60);
    for (const br of long) {
      const rise = br.path[0].y - br.path[br.path.length - 1].y;
      expect(rise / br.length, `자료 ${br.documentId}의 가지가 오른 높이 / 길이`).toBeGreaterThan(0.35);
      const lowest = Math.max(...br.path.map((pt) => pt.y));
      expect(lowest, `자료 ${br.documentId}의 가지가 출발한 자리보다 아래로 내려가지 않는다`).toBeLessThan(br.path[0].y + 12);
    }
  });

  it("바깥 가지는 끝으로 갈수록 위로 휘어 오른다", () => {
    const l = layoutTree(tree(Array.from({ length: 8 }, (_, i) => ({ id: i + 1, docs: [i + 1] }))));
    const first = l.boughs[0];
    const last = l.boughs[l.boughs.length - 1];
    for (const b of [first, last]) {
      const mid = b.path[Math.floor(b.path.length / 2)];
      const startSlope = Math.abs(mid.x - CROWN.x) / Math.max(1, CROWN.y - mid.y);
      const endSlope = Math.abs(b.tip.x - mid.x) / Math.max(1, mid.y - b.tip.y);
      expect(endSlope, `${b.categoryId}번: 뒤쪽 절반이 앞쪽 절반보다 가파르게 오른다`).toBeLessThan(startSlope);
    }
  });

  it("is deterministic: the same input gives the same picture", () => {
    const t = tree([{ id: 1, docs: [1, 2, 3] }, { id: 2, docs: [4, 5] }]);
    expect(layoutTree(t)).toEqual(layoutTree(structuredClone(t)));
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

  it("puts nodes in commit order from the trunk outwards, newest at the tip", () => {
    const l = layoutTree(tree([{ id: 1, docs: [1], commits: 6 }]));
    const b = l.branches[0];
    expect(b.nodes.map((n) => n.commit.seq)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(b.nodes.map((n) => n.s)).toEqual([0, 1, 2, 3, 4, 5].map((i) => NODE_START + i * NODE_STEP));
    const last = b.nodes[5];
    const tip = b.path[b.path.length - 1];
    const start = b.path[0];
    // 가장 새 마디가 줄기 쪽 첫 마디보다 가지 끝에 가깝다
    const d = (p: { x: number; y: number }, q: { x: number; y: number }) => Math.hypot(p.x - q.x, p.y - q.y);
    expect(d(last, tip)).toBeLessThan(d(b.nodes[0], tip));
    expect(d(b.nodes[0], start)).toBeLessThan(d(last, start));
  });

  it("adding a commit only adds a node at the tip; existing nodes do not move", () => {
    const before = layoutTree(tree([{ id: 1, docs: [1, 2], commits: 4 }]));
    const t2 = tree([{ id: 1, docs: [1, 2], commits: 4 }]);
    const extended = doc(2, 5);
    t2.branches[0].documents[1] = extended;
    const after = layoutTree(t2);
    const b0 = before.branches.find((b) => b.documentId === 2)!;
    const b1 = after.branches.find((b) => b.documentId === 2)!;
    expect(b1.nodes).toHaveLength(b0.nodes.length + 1);
    b0.nodes.forEach((n, i) => {
      expect(b1.nodes[i].x).toBeCloseTo(n.x, 9);
      expect(b1.nodes[i].y).toBeCloseTo(n.y, 9);
    });
    // 다른 자료는 그대로
    expect(after.branches.find((b) => b.documentId === 1)).toEqual(before.branches.find((b) => b.documentId === 1));
  });

  it("adding a document adds a branch without moving the existing ones", () => {
    const before = layoutTree(tree([{ id: 1, docs: [1, 2, 3] }, { id: 2, docs: [4] }]));
    const after = layoutTree(tree([{ id: 1, docs: [1, 2, 3, 9] }, { id: 2, docs: [4] }]));
    expect(after.branches).toHaveLength(before.branches.length + 1);
    for (const b of before.branches) expect(after.branches.find((x) => x.documentId === b.documentId)).toEqual(b);
    expect(after.boughs).toEqual(before.boughs);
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
});
