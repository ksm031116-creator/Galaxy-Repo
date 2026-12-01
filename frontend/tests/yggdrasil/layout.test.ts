import { describe, expect, it } from "vitest";
import type { YggTree } from "../../src/shared/api/types";
import { createDemoTree } from "../../src/yggdrasil/core/demo";
import { hash01, layoutTree, MAX_HEADING, NODE_START, NODE_STEP, type LaidBranch, type Pt, type TreeLayout } from "../../src/yggdrasil/core/layout";
import { nodeScreenPx } from "../../src/yggdrasil/core/nodeStyle";
import { fitView, labelLevels, MIN_ZOOM, placeLabels, toScreen, toWorld, zoomAt } from "../../src/yggdrasil/core/view";
import { doc, tree } from "./helpers";

const MIN_NODE_GAP = 12;
const DEG = Math.PI / 180;

/**
 * "카테고리 하나를 골라 들어간" 나무: 곁가지(서버의 branches, 고른 카테고리의 바로 아래) cats 개, 자료 docs 개.
 * 실제처럼 첫 곁가지에 절반 넘게 몰리고, 절반쯤은 한 단계 더 아래 카테고리(path 의 다음 단계)에 든다.
 * 변경 수는 lo~40 개가 섞이고 자료 1 은 늘 40 개.
 */
function mixedTree(cats: number, docs: number, lo = 1): YggTree {
  const list = Array.from({ length: cats }, (_, i) => ({ id: i + 1, docs: [] as number[] }));
  for (let d = 1; d <= docs; d++) {
    const c = hash01(d, 3) < 0.55 ? 0 : Math.floor(hash01(d, 4) * cats);
    list[Math.min(cats - 1, c)].docs.push(d);
  }
  const t = tree(list);
  for (const b of t.branches)
    b.documents = b.documents.map((x) => {
      const id = x.document.id;
      const r = hash01(id, 6);
      const path = ["Top", b.category.name, ...(r < 0.5 ? [] : r < 0.7 ? ["Papers"] : r < 0.85 ? ["Code"] : ["Code", "Old"])];
      return doc(id, id === 1 ? 40 : lo + Math.floor(hash01(id, 5) * (41 - lo)), path);
    });
  return t;
}

const CASES: Array<[number, number, number]> = [];
for (const cats of [1, 2, 6, 11]) for (const docs of [12, 30, 80]) CASES.push([cats, docs, 1]);
CASES.push([2, 80, 6], [5, 80, 1], [11, 60, 1]);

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

const segs = (path: Pt[]) => path.slice(1).map((p, i) => [path[i], p] as [Pt, Pt]);
/** 원가지·곁가지·그 아래 가지의 모든 선 */
const limbLines = (l: TreeLayout) => [l.trunk, ...l.boughs.map((b) => b.path), ...l.limbs.map((x) => x.path)];
/** 가지가 처음 뻗는 방향(위쪽 0, 오른쪽 +) */
const headingOf = (b: LaidBranch) => Math.atan2(b.path[1].x - b.path[0].x, b.path[0].y - b.path[1].y);

describe("layoutTree: 골라 들어간 카테고리 하나를 크게 본 가지", () => {
  it.each(CASES)("곁가지 %i개·자료 %i개(변경 %i~40개): 서로 다른 자료의 마디는 12px 이상 떨어져 있다", (cats, docs, lo) => {
    const l = layoutTree(mixedTree(cats, docs, lo));
    expect(l.branches).toHaveLength(docs);
    expect(closestForeignNodes(l)).toBeGreaterThanOrEqual(MIN_NODE_GAP);
  });

  it.each(CASES)("곁가지 %i개·자료 %i개(변경 %i~40개): 자료 가지(마디 줄)끼리, 그리고 다른 가지의 선과 엇갈리지 않는다", (cats, docs, lo) => {
    const l = layoutTree(mixedTree(cats, docs, lo));
    const twig = l.branches.map((b) => segs(b.path));
    for (let i = 0; i < twig.length; i++)
      for (let j = i + 1; j < twig.length; j++)
        for (const [a, b] of twig[i]) for (const [c, d] of twig[j]) if (properCross(a, b, c, d)) throw new Error(`자료 ${l.branches[i].documentId}와 ${l.branches[j].documentId}의 가지가 엇갈린다`);
    const lines = limbLines(l).flatMap(segs);
    for (let i = 0; i < twig.length; i++)
      for (const [a, b] of twig[i]) for (const [c, d] of lines) if (properCross(a, b, c, d)) throw new Error(`자료 ${l.branches[i].documentId}의 가지가 큰 가지를 가로지른다`);
  });

  it.each(CASES)("곁가지 %i개·자료 %i개(변경 %i~40개): 어떤 가지 구간도 끝이 시작보다 아래로 가지 않고, 80°보다 눕지 않는다", (cats, docs, lo) => {
    const l = layoutTree(mixedTree(cats, docs, lo));
    expect(MAX_HEADING).toBeLessThanOrEqual(80);
    const all = [...limbLines(l), ...l.branches.map((b) => b.path)];
    for (const path of all)
      for (const [a, b] of segs(path)) {
        expect(b.y, "처지는 구간").toBeLessThanOrEqual(a.y + 1e-9);
        const len = Math.hypot(b.x - a.x, b.y - a.y);
        if (len > 1e-6) expect(Math.abs(Math.atan2(b.x - a.x, a.y - b.y))).toBeLessThanOrEqual(MAX_HEADING * DEG + 1e-9);
      }
  });

  it.each([2, 3, 5, 6, 11])("곁가지 %i개: 원가지의 서로 다른 높이에서 좌우 모두로 갈라진다", (cats) => {
    const l = layoutTree(mixedTree(cats, 60));
    expect(l.boughs).toHaveLength(cats);
    const ys = l.boughs.map((b) => b.path[0].y).sort((a, b) => a - b);
    for (let i = 1; i < ys.length; i++) expect(ys[i] - ys[i - 1], "갈라지는 높이가 같다").toBeGreaterThan(10);
    const sides = new Set(l.boughs.map((b) => Math.sign(b.tip.x - b.path[0].x)));
    expect(sides.has(-1) && sides.has(1), "좌우 한쪽으로만 갈라진다").toBe(true);
    // 원가지 위에 붙는다
    for (const b of l.boughs) expect(l.trunk.some((p) => Math.hypot(p.x - b.path[0].x, p.y - b.path[0].y) < 1e-6)).toBe(true);
  });

  it.each(CASES)("곁가지 %i개·자료 %i개(변경 %i~40개): 자료 가지의 시작점은 한 점이나 한 원 위에 모이지 않고 여러 높이에 흩어진다", (cats, docs, lo) => {
    const l = layoutTree(mixedTree(cats, docs, lo));
    const starts = l.branches.map((b) => b.path[0]);
    const distinct = new Set(starts.map((p) => `${Math.round(p.x / 4)},${Math.round(p.y / 4)}`));
    expect(distinct.size).toBeGreaterThanOrEqual(Math.ceil(docs * 0.75));
    // 기준: 나무 높이의 30%(자료가 적고 가지가 길면 높이 대부분이 자료 가지라 150px 로 둔다)
    const spread = Math.min((l.bounds.maxY - l.bounds.minY) * 0.3, 150);
    const sy = starts.map((p) => p.y);
    expect(Math.max(...sy) - Math.min(...sy)).toBeGreaterThan(spread);
    // 한 원 위도 아니다: 원가지 밑동에서 잰 거리가 넓게 퍼져 있다
    const r = starts.map((p) => Math.hypot(p.x, p.y));
    expect(Math.max(...r) - Math.min(...r)).toBeGreaterThan(spread);
  });

  it("원가지는 화면 아래 밖에서 들어와 위로 가며 가늘어지고, 곁가지도 끝으로 갈수록 가늘다", () => {
    const l = layoutTree(mixedTree(5, 80));
    expect(l.trunk[0].y).toBeGreaterThan(l.bounds.maxY + 100);
    expect(l.trunkWidths).toHaveLength(l.trunk.length);
    for (let i = 1; i < l.trunkWidths.length; i++) expect(l.trunkWidths[i]).toBeLessThanOrEqual(l.trunkWidths[i - 1] + 1e-9);
    const thickest = Math.max(...l.boughs.flatMap((b) => b.widths));
    expect(l.trunkWidths[0]).toBeGreaterThan(thickest);
    for (const b of [...l.boughs, ...l.limbs]) {
      expect(b.widths).toHaveLength(b.path.length);
      for (let i = 1; i < b.widths.length; i++) expect(b.widths[i]).toBeLessThanOrEqual(b.widths[i - 1] + 1e-9);
    }
    // 자료가 많은 곁가지가 더 굵다
    const byDocs = [...l.boughs].sort((a, b) => b.documents - a.documents);
    expect(byDocs[0].widths[0]).toBeGreaterThan(byDocs[byDocs.length - 1].widths[0]);
  });

  it("곁가지 아래 카테고리(path 의 다음 단계)는 이름 있는 가지로 한 번 더 갈라지고, 그 자료는 그 가지에 붙는다", () => {
    const t = tree([{ id: 1, docs: [] }, { id: 2, docs: [] }]);
    t.branches[0].documents = [doc(1, 5, ["Top", "Cat 1"]), doc(2, 5, ["Top", "Cat 1", "Papers"]), doc(3, 5, ["Top", "Cat 1", "Papers"]), doc(4, 5, ["Top", "Cat 1", "Code", "Old"])];
    t.branches[1].documents = [doc(5, 5, ["Top", "Cat 2"])];
    const l = layoutTree(t);
    const papers = l.limbs.find((x) => x.name === "Papers")!;
    expect(papers.categoryId).toBe(1);
    expect(papers.depth).toBe(2);
    expect(l.limbs.find((x) => x.name === "Old")!.depth).toBe(3);
    const onPath = (p: Pt, path: Pt[]) => path.some((q) => Math.hypot(q.x - p.x, q.y - p.y) < 1e-6);
    for (const id of [2, 3]) expect(onPath(l.branches.find((b) => b.documentId === id)!.path[0], papers.path), `자료 ${id}`).toBe(true);
    expect(l.branches.map((b) => b.categoryId).sort()).toEqual([1, 1, 1, 1, 2]);
  });

  it("is deterministic: the same input gives the same picture", () => {
    const t = mixedTree(6, 80);
    expect(layoutTree(t)).toEqual(layoutTree(structuredClone(t)));
  });

  it("puts nodes in commit order along the twig, NODE_STEP apart, newest at the tip", () => {
    const l = layoutTree(tree([{ id: 1, docs: [1, 2], commits: 6 }]));
    const b = l.branches[0];
    expect(b.nodes.map((n) => n.commit.seq)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(b.nodes[0].s).toBeCloseTo(NODE_START, 9);
    b.nodes.forEach((n, i) => expect(n.s - b.nodes[0].s).toBeCloseTo(i * NODE_STEP, 9));
    expect(b.length).toBeGreaterThan(b.nodes[5].s);
    // 마디는 가지 선 위에 있다
    for (const n of b.nodes) expect(Math.min(...segs(b.path).map(([p, q]) => distSeg(n, p, q)))).toBeLessThan(1e-6);
  });

  it("adding a commit adds a node at the tip; every twig keeps its direction, order and side", () => {
    const base = mixedTree(2, 30);
    const before = layoutTree(base);
    const t2 = structuredClone(base);
    const branch = t2.branches.find((b) => b.documents.some((d) => d.document.id === 7))!;
    const i = branch.documents.findIndex((d) => d.document.id === 7);
    const old = branch.documents[i];
    branch.documents[i] = doc(7, old.total_commits + 1, old.document.category_path);
    const after = layoutTree(t2);
    const b0 = before.branches.find((b) => b.documentId === 7)!;
    const b1 = after.branches.find((b) => b.documentId === 7)!;
    expect(b1.nodes).toHaveLength(b0.nodes.length + 1);
    b0.nodes.forEach((n, k) => expect(b1.nodes[k].s).toBeCloseTo(n.s, 9));
    for (const b of before.branches) {
      const a = after.branches.find((x) => x.documentId === b.documentId)!;
      expect(headingOf(a), `자료 ${b.documentId}의 방향`).toBeCloseTo(headingOf(b), 9);
    }
    // 곁가지가 갈라지는 순서(아래부터)와 좌우도 그대로
    const order = (l: TreeLayout) => [...l.boughs].sort((x, y) => y.path[0].y - x.path[0].y).map((x) => `${x.categoryId}:${Math.sign(x.tip.x - x.path[0].x)}`);
    expect(order(after)).toEqual(order(before));
    // 같은 가지에 바로 달린 자료의 순서(아래부터)도 그대로
    const twigsOf = (l: TreeLayout, ids: number[]) => l.branches.filter((x) => ids.includes(x.documentId)).sort((x, y) => y.path[0].y - x.path[0].y).map((x) => x.documentId);
    const direct = base.branches[0].documents.filter((d) => d.document.category_path.length === 2).map((d) => d.document.id);
    expect(twigsOf(after, direct)).toEqual(twigsOf(before, direct));
  });

  it("keeps the branch data the canvas uses (id, title, category, path, nodes, length)", () => {
    const l = layoutTree(mixedTree(2, 12));
    for (const b of l.branches) {
      expect(b.title).toBe(`Doc ${b.documentId}`);
      expect(b.path.length).toBeGreaterThan(1);
      expect(b.length).toBeGreaterThan(0);
    }
    expect(l.nodeCount).toBe(l.branches.reduce((n, b) => n + b.nodes.length, 0));
    expect(l.boughs.map((b) => b.categoryId)).toEqual([1, 2]);
    expect(l.boughs.map((b) => b.name)).toEqual(["Cat 1", "Cat 2"]);
  });

  it("handles an empty tree and a single document", () => {
    const empty = layoutTree({ ...tree([]), branches: [] });
    expect(empty.branches).toEqual([]);
    expect(empty.trunk.length).toBeGreaterThan(1);
    const one = layoutTree(tree([{ id: 1, docs: [1], commits: 1 }]));
    expect(one.branches).toHaveLength(1);
    expect(one.nodeCount).toBe(1);
  });

  it("긴 자료 가지가 많은 나무(곁가지 2개·자료 80개·변경 6~40개)도 1초 안에 배치한다", () => {
    // 고치기 전에는 3.4초 걸려 화면이 멈췄다(밀어 올릴 때마다 모든 선분 짝을 다시 검사)
    const t = createDemoTree(80, { tops: 1, boughs: 2, levels: 2, commits: [6, 40] });
    layoutTree(t);
    const t0 = performance.now();
    layoutTree(t);
    expect(performance.now() - t0).toBeLessThan(1000);
  });

  it("lays out the 80-document demo quickly", () => {
    const t0 = performance.now();
    const l = layoutTree(createDemoTree(80, { tops: 1, boughs: 11, levels: 3 }));
    expect(performance.now() - t0).toBeLessThan(2000);
    expect(l.branches).toHaveLength(80);
    expect(closestForeignNodes(l)).toBeGreaterThanOrEqual(MIN_NODE_GAP);
  });
});

function distSeg(p: Pt, a: Pt, b: Pt): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len2 = dx * dx + dy * dy;
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2));
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
}

describe("demo tree for the branch view", () => {
  it("can ask for one top category with K sub-categories and deeper levels", () => {
    const t = createDemoTree(80, { tops: 1, boughs: 5, levels: 3 });
    const docs = t.branches.flatMap((b) => b.documents);
    expect(docs).toHaveLength(80);
    expect(new Set(docs.map((d) => d.document.category_path[1])).size).toBe(5);
    expect(docs.some((d) => d.document.category_path.length === 3)).toBe(true);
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

  it.each([
    [2, 80, 6],
    [5, 80, 1],
    [11, 60, 1],
  ])("전체 보기(곁가지 %i개·자료 %i개): 가지 전체가 화면에 들어오고, 마디는 점 하나로 뭉개지지 않는다", (cats, docs, lo) => {
    const l = layoutTree(mixedTree(cats, docs, lo));
    const v = fitView(l.bounds, 1280, 720);
    expect(v.k).toBeGreaterThan(MIN_ZOOM); // 최소 배율에 걸려 잘리지 않았다
    for (const size of [6, 7, 10]) expect(nodeScreenPx(size, v.k)).toBeGreaterThanOrEqual(3);
    // 원가지 밑동은 화면 아래쪽에 있다
    expect(toScreen(v, { x: 0, y: 0 }).y).toBeGreaterThan(720 * 0.8);
  });

  it("이름표가 화면에서 겹치면 번갈아 높낮이를 준다", () => {
    expect(labelLevels([0, 300, 600], 90)).toEqual([0, 0, 0]);
    const lv = labelLevels([0, 40, 80, 400], 90);
    expect(lv[1]).not.toBe(lv[0]);
    expect(lv[2]).not.toBe(lv[1]);
    expect(lv[3]).toBe(0);
  });

  it("곁가지 이름표는 어디에 놓여도(높이가 달라도) 서로 겹치지 않게 비켜 선다", () => {
    const anchors = [
      { x: 100, y: 300 },
      { x: 130, y: 305 },
      { x: 160, y: 310 },
      { x: 110, y: 290 },
      { x: 600, y: 300 },
    ];
    const w = 120;
    const h = 20;
    const at = placeLabels(anchors, w, h);
    expect(at).toHaveLength(anchors.length);
    for (let i = 0; i < at.length; i++)
      for (let j = i + 1; j < at.length; j++) {
        const apart = Math.abs(at[i].x - at[j].x) >= w || Math.abs(at[i].y - at[j].y) >= h;
        expect(apart, `${i}와 ${j}`).toBe(true);
      }
    // 혼자 떨어진 이름표는 제자리
    expect(at[4]).toEqual(anchors[4]);
  });
});
