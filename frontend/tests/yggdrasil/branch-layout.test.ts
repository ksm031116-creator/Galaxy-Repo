// 가지 화면의 배치: 누른 가지가 그대로 확대된 모습. 겹치지 않고 처지지 않으며, 방향이 앞 화면에서 이어진다.
import { describe, expect, it, vi } from "vitest";
import type { YggOverviewCategory, YggTree } from "../../src/shared/api/types";
import { branchScene, sceneQuery, type BranchScene } from "../../src/yggdrasil/core/branchScene";
import { hash01, layoutBranch, SMALL_STEP, type BranchLayout, type Pt } from "../../src/yggdrasil/core/layout";
import { createDemoMethods } from "../../src/yggdrasil/core/demo";
import { topAngles } from "../../src/yggdrasil/core/overviewTree";
import { fitBox, toScreen, toWorld, zoomAt } from "../../src/yggdrasil/core/view";
import { drawStatic, LABEL_MIN_PX, screenLabels } from "../../src/yggdrasil/ui/drawTree";
import { doc } from "./helpers";

type KidSpec = { docs: number; commits?: [number, number]; sub?: number };

/** 맨 위 X(1) 아래에 곁가지들. sub 가 있으면 그만큼 아래 카테고리(구슬), 없으면 마지막 단계(자료 docs 개). direct 는 X 에 바로 든 자료 수 */
function world(kids: KidSpec[], direct = 0, commits: [number, number] = [1, 12]) {
  const cats: YggOverviewCategory[] = [];
  const docsBy = new Map<number, ReturnType<typeof doc>[]>();
  let nextDoc = 1;
  const mkDocs = (cat: number, n: number, range: [number, number], path: string[]) => {
    const list = Array.from({ length: n }, () => {
      const id = nextDoc++;
      return doc(id, range[0] + Math.floor(hash01(id, 7) * (range[1] - range[0] + 1)), path);
    });
    docsBy.set(cat, list);
    return list;
  };
  const total = { docs: 0, commits: 0 };
  const xDocs = mkDocs(1, direct, commits, ["X"]);
  const xCommits = xDocs.reduce((s, d) => s + d.total_commits, 0);
  kids.forEach((k, i) => {
    const id = 10 + i;
    let docs = 0;
    let cm = 0;
    if (k.sub) {
      for (let j = 0; j < k.sub; j++) {
        const sid = 100 + i * 20 + j;
        const list = mkDocs(sid, k.docs, k.commits ?? commits, ["X", `K${i}`, `S${j}`]);
        const c = list.reduce((s, d) => s + d.total_commits, 0);
        cats.push({ id: sid, parent_id: id, name: `S${j}`, color_index: 0, documents: list.length, commits: c });
        docs += list.length;
        cm += c;
      }
    } else {
      const list = mkDocs(id, k.docs, k.commits ?? commits, ["X", `K${i}`]);
      docs = list.length;
      cm = list.reduce((s, d) => s + d.total_commits, 0);
    }
    cats.push({ id, parent_id: 1, name: `곁가지 ${i}`, color_index: 0, documents: docs, commits: cm });
    total.docs += docs;
    total.commits += cm;
  });
  cats.push({ id: 1, parent_id: null, name: "X", color_index: 0, documents: total.docs + direct, commits: total.commits + xCommits });
  const scene = branchScene(cats, 1)!;
  const q = sceneQuery(scene);
  const per = q?.max_per_category ?? 12;
  const tree: YggTree = {
    generated_at: "",
    total_documents: 0,
    shown_documents: 0,
    branches: (q?.direct_category_ids ?? []).filter((id) => docsBy.get(id)?.length).map((id) => ({ category: { id, name: String(id), color_index: 0 }, documents: [...docsBy.get(id)!].sort((a, b) => b.total_commits - a.total_commits).slice(0, per) })),
    storage: { objects: 0, full_objects: 0, delta_objects: 0, raw_bytes: 0, stored_bytes: 0, saved_ratio: 0, deduplicated: 0, originals: { files: 0, bytes: 0 } },
  };
  return { cats, scene, tree };
}

function cross(a: Pt, b: Pt, c: Pt, d: Pt): boolean {
  const o = (p: Pt, q: Pt, r: Pt) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
  const o1 = o(a, b, c);
  const o2 = o(a, b, d);
  const o3 = o(c, d, a);
  const o4 = o(c, d, b);
  return ((o1 > 1e-9 && o2 < -1e-9) || (o1 < -1e-9 && o2 > 1e-9)) && ((o3 > 1e-9 && o4 < -1e-9) || (o3 < -1e-9 && o4 > 1e-9));
}
const segs = (p: Pt[]) => p.slice(1).map((q, i) => [p[i], q] as const);

/** 위 5번의 수치: 다른 자료의 마디 ≥ 12, 마디 줄의 교차 0, 구슬·이름표 겹침 0, 처짐 0. 어긴 것을 모아 한 번에 본다 */
function expectClean(l: BranchLayout) {
  const bad: string[] = [];
  const nodes = l.branches.flatMap((b) => b.nodes.map((n) => ({ x: n.x, y: n.y, doc: b.documentId })));
  for (let i = 0; i < nodes.length; i++)
    for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i];
      const b = nodes[j];
      if (a.doc !== b.doc && Math.abs(a.x - b.x) < 12 && Math.abs(a.y - b.y) < 12 && Math.hypot(a.x - b.x, a.y - b.y) < 12) bad.push(`nodes ${a.doc}/${b.doc}`);
    }
  // 마디 줄(밑동 줄기는 붙는 가지에 닿으므로 뺀다)끼리, 그리고 다른 가지와 엇갈리지 않는다
  const twig = l.branches.map((b) => ({ id: b.documentId, s: segs(b.path).slice(1) }));
  const big = [segs(l.trunk), ...l.boughs.map((b) => segs(b.path)), ...l.limbs.map((b) => segs(b.path))].flat();
  for (let i = 0; i < twig.length; i++) {
    for (let j = i + 1; j < twig.length; j++) for (const [a, b] of twig[i].s) for (const [c, d] of twig[j].s) if (cross(a, b, c, d)) bad.push(`twigs ${twig[i].id}/${twig[j].id}`);
    for (const [a, b] of twig[i].s) for (const [c, d] of big) if (cross(a, b, c, d)) bad.push(`twig ${twig[i].id} x limb`);
  }
  // 이름표끼리, 이름표와 구슬, 구슬끼리
  const boxes = l.labels;
  for (let i = 0; i < boxes.length; i++)
    for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i];
      const b = boxes[j];
      if (a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h) bad.push(`labels ${a.text}/${b.text}`);
    }
  const orbs = l.boughs.flatMap((b) => (b.orb ? [b.orb] : []));
  for (const a of boxes)
    for (const o of orbs) {
      const nx = Math.max(a.x, Math.min(o.x, a.x + a.w));
      const ny = Math.max(a.y, Math.min(o.y, a.y + a.h));
      if (Math.hypot(o.x - nx, o.y - ny) < o.r) bad.push(`label ${a.text} x orb`);
    }
  for (let i = 0; i < orbs.length; i++) for (let j = i + 1; j < orbs.length; j++) if (Math.hypot(orbs[i].x - orbs[j].x, orbs[i].y - orbs[j].y) <= orbs[i].r + orbs[j].r) bad.push("orbs");
  // 처짐 없음: 어떤 구간도 끝이 시작보다 아래로 가지 않는다
  for (const p of [l.trunk, ...l.boughs.map((b) => b.path), ...l.limbs.map((b) => b.path), ...l.branches.map((b) => b.path)]) for (const [a, b] of segs(p)) if (b.y > a.y + 1e-6) bad.push("droop");
  for (const m of l.minis) if (m.e.y > m.p.y + 1e-6) bad.push("mini droop");
  expect(bad).toEqual([]);
}

describe("layoutBranch: 곁가지 모양", () => {
  it.each([
    ["곁가지 1개(구슬)", [{ docs: 3, sub: 2 }]],
    ["곁가지 2개(둘 다 구슬)", [{ docs: 4, sub: 5 }, { docs: 2, sub: 7 }]],
    ["곁가지 7개(구슬 1 + 마디 6)", [{ docs: 3, sub: 4 }, { docs: 6 }, { docs: 4 }, { docs: 3 }, { docs: 2 }, { docs: 1 }, { docs: 1 }]],
    ["마디 곁가지 4개(자료 15·8·5·4)", [{ docs: 15 }, { docs: 8 }, { docs: 5 }, { docs: 4 }]],
    ["곁가지 13개", Array.from({ length: 13 }, (_, i) => (i % 3 === 0 ? { docs: 2, sub: 3 } : { docs: 1 + (i % 5) }))],
  ] as Array<[string, KidSpec[]]>)("%s: 겹침·처짐 없음", (_name, kids) => {
    const { scene, tree } = world(kids, 2);
    // 화면은 원가지를 굵게(girth), 이름표를 크게(unit) 다시 놓기도 한다: 그때도
    for (const opts of [{}, { girth: 40, unit: 2 }, { girth: 70, unit: 3 }]) {
      const l = layoutBranch(scene, tree, opts);
      expectClean(l);
      expect(l.boughs).toHaveLength(kids.length);
    }
  });

  it("구슬은 더 들어갈 곳이 있는 곁가지에만, 마디는 마지막 단계 곁가지와 X 에 바로 든 자료에만", () => {
    const { scene, tree } = world([{ docs: 3, sub: 4 }, { docs: 6 }, { docs: 2 }], 3);
    const l = layoutBranch(scene, tree);
    expect(l.boughs.map((b) => [b.categoryId, b.kind, !!b.orb])).toEqual([
      [10, "orb", true],
      [11, "leaf", false],
      [12, "leaf", false],
    ]);
    expect(new Set(l.branches.map((b) => b.categoryId))).toEqual(new Set([1, 11, 12]));
    expect(l.branches.every((b) => b.small)).toBe(true);
    expect(l.labels.filter((a) => a.kind !== "mini").map((a) => a.categoryId).sort()).toEqual([10, 11, 12]);
  });

  it("맨 위 카테고리(곁가지가 모두 구슬)에는 마디가 없다", () => {
    const { scene, tree } = world([{ docs: 3, sub: 4 }, { docs: 3, sub: 2 }]);
    expect(sceneQuery(scene)).toBeNull();
    const l = layoutBranch(scene, null);
    expect(l.nodeCount).toBe(0);
    expect(l.boughs.every((b) => b.kind === "orb")).toBe(true);
    expect(tree.branches).toEqual([]);
  });

  it("작은 마디: 간격 SMALL_STEP, 자료마다 최근 12개, 더 있으면 흐리게", () => {
    const { scene, tree } = world([{ docs: 3, commits: [20, 20] }, { docs: 2, sub: 2 }]);
    const l = layoutBranch(scene, tree);
    for (const b of l.branches) {
      expect(b.nodes).toHaveLength(12);
      expect(b.faded).toBe(true);
      expect(Math.hypot(b.nodes[1].x - b.nodes[0].x, b.nodes[1].y - b.nodes[0].y)).toBeCloseTo(SMALL_STEP, 0);
      expect(b.nodes.at(-1)!.commit.seq).toBe(20); // 가지 끝이 최신
    }
  });
});

describe("layoutBranch: 마지막 단계(곁가지 없이 큰 마디)", () => {
  it.each([5, 30, 80])("자료 %i개 × 변경 1~40개: 겹침·처짐 없음", (n) => {
    const { scene, tree } = world([], n, [1, 40]);
    expect(scene.final).toBe(true);
    expect(sceneQuery(scene)).toEqual({ direct_category_ids: [1], max_per_category: 80 });
    for (const opts of [{}, { girth: 60, unit: 2.5 }]) {
      const l = layoutBranch(scene, tree, opts);
      expect(l.final).toBe(true);
      expect(l.boughs).toEqual([]);
      expect(l.branches).toHaveLength(n);
      expect(l.branches.every((b) => !b.small)).toBe(true);
      expectClean(l);
    }
  });

  it("잔가지 길이·마디 자리는 가장 큰 seq 가 아니라 보여 주는 변경 수로: seq 가 1~200 으로 흩어져도 크기가 같다", () => {
    const { scene, tree } = world([], 80, [1, 30]);
    // 서버는 자료마다 최근 것만 준다: 같은 개수를 seq 만 뒤로 밀어(자료마다 0~170) 앞에 변경이 더 있는 것처럼.
    // 무게(전체 변경 수)는 두 경우 같게 두고 seq 만 다르게 한다
    const shift = (move: boolean): YggTree => ({
      ...tree,
      branches: tree.branches.map((b) => ({
        ...b,
        documents: b.documents.map((d) => {
          const off = Math.floor(hash01(d.document.id, 3) * 171);
          return { ...d, total_commits: d.total_commits + off, commits: d.commits.map((c) => ({ ...c, seq: c.seq + (move ? off : 0) })) };
        }),
      })),
    });
    const shifted = shift(true);
    const base = layoutBranch(scene, shift(false));
    const t0 = performance.now();
    const far = layoutBranch(scene, shifted);
    const ms = performance.now() - t0;
    expect(far.bounds).toEqual(base.bounds);
    for (const b of far.branches) {
      // 보이는 첫 변경이 잔가지의 첫 자리, 앞에 더 있으면 흐리게
      const ref = base.branches.find((x) => x.documentId === b.documentId)!;
      expect(b.nodes.map((n) => [n.x, n.y])).toEqual(ref.nodes.map((n) => [n.x, n.y]));
      expect(b.faded).toBe(b.nodes[0].commit.seq > 1);
    }
    expect(ms).toBeLessThan(2000);
  });
});

describe("선택한 자료가 이 화면에 없을 때", () => {
  // 버그: dimmed = selectedDoc !== null 이라, ?doc= 의 자료가 이 화면의 배치에 없어도 모든 잔가지가 40% 로 흐려졌다
  const alphas = (L: BranchLayout, selectedDoc: number | null) => {
    const seen: number[] = [];
    const rec: Record<string, unknown> = {};
    const g = new Proxy(rec, {
      get: (t, p) => (p in t ? t[p as string] : p === "createRadialGradient" || p === "createLinearGradient" ? () => ({ addColorStop() {} }) : p === "measureText" ? () => ({ width: 10 }) : () => {}),
      set: (t, p, v) => {
        if (p === "globalAlpha") seen.push(v as number);
        if (p === "strokeStyle" && typeof v === "string") {
          const m = /rgba\(\d+,\d+,\d+,([\d.]+)\)/.exec(v);
          if (m) seen.push(Number(m[1]));
        }
        t[p as string] = v;
        return true;
      },
    }) as unknown as CanvasRenderingContext2D;
    for (const k of [0.3, 1]) drawStatic(g, L, { k, tx: 400, ty: 500 }, 800, 600, 1, { selectedDoc, selectedCommit: null, tint: [120, 200, 160], hotCategory: null, font: "sans-serif" });
    return seen;
  };
  it("고른 자료가 배치에 없으면 잔가지·마디를 흐리게 하지 않는다", () => {
    const spy = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null); // 마디 무늬 그림은 없어도 된다
    const { scene, tree } = world([], 5);
    const L = layoutBranch(scene, tree);
    const dim = (v: number[]) => v.some((a) => Math.abs(a - 0.4) < 1e-9 || Math.abs(a - 0.82 * 0.4) < 1e-6);
    expect(dim(alphas(L, L.branches[0].documentId))).toBe(true); // 있으면 나머지는 흐리게
    expect(dim(alphas(L, 999_999))).toBe(false);
    expect(dim(alphas(L, null))).toBe(false);
    spy.mockRestore();
  });
});

describe("방향: 앞 화면에서 이어진다", () => {
  const overview = (): YggOverviewCategory[] => [
    { id: 1, parent_id: null, name: "연구", color_index: 0, documents: 30, commits: 300 },
    { id: 2, parent_id: null, name: "학습", color_index: 1, documents: 20, commits: 200 },
    { id: 11, parent_id: 1, name: "복원력", color_index: 0, documents: 20, commits: 200 },
    { id: 12, parent_id: 1, name: "자율 지게차", color_index: 0, documents: 10, commits: 100 },
    { id: 111, parent_id: 11, name: "시나리오", color_index: 0, documents: 12, commits: 120 },
    { id: 112, parent_id: 11, name: "논문", color_index: 0, documents: 8, commits: 80 },
    { id: 1111, parent_id: 111, name: "취약점", color_index: 0, documents: 5, commits: 50 },
    { id: 1112, parent_id: 111, name: "피싱", color_index: 0, documents: 7, commits: 70 },
    { id: 21, parent_id: 2, name: "강의", color_index: 1, documents: 20, commits: 200 },
  ];

  it("맨 위 카테고리는 첫 화면에서 그 큰 가지가 뻗은 쪽으로: 왼쪽 가지는 오른쪽 아래에서 들어와 왼쪽 위로", () => {
    const cats = overview();
    const ang = topAngles(cats);
    expect(ang.get(1)!).toBeLessThan(0);
    expect(ang.get(2)!).toBeGreaterThan(0);
    const left = layoutBranch(branchScene(cats, 1)!, null);
    expect(left.heading).toBeLessThan(0);
    expect(left.trunk[0].x).toBeGreaterThan(0); // 화면 밖 시작점이 오른쪽 아래
    expect(left.trunk[0].y).toBeGreaterThan(0);
    const right = layoutBranch(branchScene(cats, 2)!, null);
    expect(right.heading).toBeGreaterThan(0);
    expect(right.trunk[0].x).toBeLessThan(0); // 왼쪽 아래에서 들어온다
  });

  it("아래 단계는 부모 화면에서 그 곁가지가 뻗은 방향을 이어받는다(±65° 안)", () => {
    const cats = overview();
    for (const [parent, child] of [
      [1, 11],
      [1, 12],
      [11, 111],
      [111, 1111],
    ]) {
      const p = layoutBranch(branchScene(cats, parent)!, null);
      const bough = p.boughs.find((b) => b.categoryId === child)!;
      const lim = (65 * Math.PI) / 180;
      const want = Math.max(-lim, Math.min(lim, bough.heading));
      expect(branchScene(cats, child)!.heading).toBeCloseTo(want, 9);
      // 그 곁가지가 실제로 그 방향으로 뻗어 있다
      const [a, b] = bough.path;
      expect(Math.atan2(b.x - a.x, a.y - b.y)).toBeCloseTo(bough.heading, 6);
    }
  });

  it("방향은 자료(문서)에 기대지 않는다: 자료가 달라도 같은 카테고리 구조면 같은 방향", () => {
    const cats = overview();
    const a: BranchScene = branchScene(cats, 111)!;
    const changed = cats.map((c) => (c.id === 1112 ? { ...c } : c));
    expect(branchScene(changed, 111)!.heading).toBe(a.heading);
  });

  it("같은 입력이면 같은 결과", () => {
    const { scene, tree } = world([{ docs: 3, sub: 4 }, { docs: 6 }, { docs: 2 }], 3);
    expect(layoutBranch(scene, tree)).toEqual(layoutBranch(structuredClone(scene), structuredClone(tree)));
  });
});

describe("구슬이 원가지 가까이 붙을 때", () => {
  // 버그(12-01 밤 눈으로 확인): 구슬 둘레의 자리 막대가 이어지는 줄기와 늘 닿아, 위쪽을 끝없이(9000px) 밀어 올려
  // 원가지가 화면을 가로지르는 긴 직선이 되고 가지는 가운데 점처럼 작아졌다
  it("demo(맨 위 3개 중 오른쪽, 곁가지 4개·3단계)에서도 원가지가 터무니없이 길어지지 않는다", async () => {
    const demo = createDemoMethods(80, { tops: 3, boughs: 4, levels: 3, commits: [1, 40] });
    const cats = (await demo.getYggOverview()).categories;
    for (const id of [1, 2, 3]) {
      const scene = branchScene(cats, id)!;
      const q = sceneQuery(scene);
      const l = layoutBranch(scene, q ? await demo.getYggTree(q) : null);
      for (const [a, b] of segs(l.trunk.slice(4))) expect(Math.hypot(b.x - a.x, b.y - a.y)).toBeLessThan(700);
      expect(l.bounds.maxY - l.bounds.minY).toBeLessThan(2500);
      expectClean(l);
    }
  });

  it("demo(곁가지 11개, 자료 120개)에서도 원가지가 터무니없이 길어지지 않는다", async () => {
    const demo = createDemoMethods(120, { tops: 1, boughs: 11, levels: 2, commits: [1, 30] });
    const scene = branchScene((await demo.getYggOverview()).categories, 1)!;
    const tree = await demo.getYggTree(sceneQuery(scene)!);
    // 화면은 크게 줄여 볼 때 이름표·작은 마디를 키운다(unit): 그 배율에서도
    for (let i = 10; i <= 30; i++) {
      const unit = i / 10;
      const l = layoutBranch(scene, tree, { unit });
      for (const [a, b] of segs(l.trunk.slice(4))) expect(Math.hypot(b.x - a.x, b.y - a.y)).toBeLessThan(700);
      expectClean(l);
    }
  });
});

describe("view math", () => {
  it("fits the branch into the canvas and round-trips points", () => {
    const { scene, tree } = world([{ docs: 3 }]);
    const l = layoutBranch(scene, tree);
    const v = fitBox(l.bounds, 800, 600);
    const p = { x: 12, y: -40 };
    const back = toWorld(v, toScreen(v, p));
    expect(back.x).toBeCloseTo(p.x);
    expect(back.y).toBeCloseTo(p.y);
    // 원가지 밑동은 화면 아래쪽에 있다(아래 구석·아래 변에서 들어온다)
    expect(toScreen(v, { x: 0, y: 0 }).y).toBeGreaterThan(600 * 0.8);
  });

  it("zooms around the cursor and keeps that point still", () => {
    const v = { k: 1, tx: 0, ty: 0 };
    const z = zoomAt(v, 2, 100, 50);
    expect(toWorld(z, { x: 100, y: 50 })).toEqual({ x: 100, y: 50 });
    expect(zoomAt(v, 1000, 0, 0).k).toBeLessThanOrEqual(8);
    expect(zoomAt(v, 0.0001, 0, 0).k).toBeGreaterThanOrEqual(0.15);
  });
});

describe("가지 끝으로 갈수록 가늘게(뭉툭한 끝 없음)", () => {
  /** 이어지는 구간 사이 굵기가 반 이하로 떨어지지 않는다 */
  const smooth = (w: number[]) => w.slice(1).every((x, i) => x >= 0.5 * w[i] - 1e-9);
  it.each([
    ["맨 위·구슬 2개", world([{ docs: 3, sub: 4 }, { docs: 3, sub: 2 }])],
    ["구슬+마디 곁가지", world([{ docs: 3, sub: 4 }, { docs: 6 }, { docs: 2 }], 3)],
    ["마지막 단계·자료 5개", world([], 5, [1, 40])],
    ["마지막 단계·자료 80개", world([], 80, [1, 40])],
  ])("%s", (_n, { scene, tree }) => {
    for (const opts of [{}, { girth: 40, unit: 2 }]) {
      const l = layoutBranch(scene, tree, opts);
      const visible = l.trunkWidths.slice(4); // 화면 밖에서 들어오는 넓은 부분 다음부터
      expect(smooth(visible), JSON.stringify(visible.map((x) => +x.toFixed(2)))).toBe(true);
      for (const b of [...l.boughs, ...l.limbs]) expect(smooth(b.widths), JSON.stringify(b.widths.map((x) => +x.toFixed(2)))).toBe(true);
      const tip = visible[visible.length - 1];
      const end = l.trunk[l.trunk.length - 1];
      const next = [...l.boughs, ...l.limbs].find((b) => Math.hypot(b.path[0].x - end.x, b.path[0].y - end.y) < 1e-6);
      // 원가지 끝은 그 끝을 잇는 가지의 시작 굵기(그보다 굵지 않게), 잔가지가 이으면 가는 끝(2 이하)
      if (next) {
        expect(tip).toBeLessThanOrEqual(next.widths[0] + 1e-9);
        if (!("orb" in next && next.orb)) expect(next.widths[next.widths.length - 1]).toBeLessThanOrEqual(2); // 그 가지도 가는 끝으로
      } else {
        expect(tip).toBeLessThanOrEqual(2);
        expect(tip).toBeLessThan(visible[0] * 0.5);
      }
      for (const b of l.boughs.filter((x) => x.kind === "leaf")) expect(b.widths[b.widths.length - 1]).toBeLessThanOrEqual(1);
    }
  });
});

describe("처음 보기의 여백", () => {
  it("내용이 위쪽 48px(길 표시·버튼 줄) 아래, 좌우·아래 16px 안에 들어온다", () => {
    const { scene, tree } = world([], 5, [1, 40]);
    const l = layoutBranch(scene, tree);
    const v = fitBox(l.bounds, 1122, 560, 1.6);
    const tl = toScreen(v, { x: l.bounds.minX, y: l.bounds.minY });
    const br = toScreen(v, { x: l.bounds.maxX, y: l.bounds.maxY });
    expect(tl.y).toBeGreaterThanOrEqual(48 - 1e-6);
    expect(tl.x).toBeGreaterThanOrEqual(16 - 1e-6);
    expect(br.x).toBeLessThanOrEqual(1122 - 16 + 1e-6);
    expect(br.y).toBeLessThanOrEqual(560 - 16 + 1e-6);
  });
});

describe("이름표의 화면 자리", () => {
  it("작게 볼 때도 글자는 화면에서 11px 아래로 줄지 않고, 자리가 모자라면 변경이 적은 것부터 숨긴다", () => {
    const { scene, tree } = world(Array.from({ length: 13 }, (_, i) => (i % 3 === 0 ? { docs: 2, sub: 3 } : { docs: 1 + (i % 5) })), 2);
    const l = layoutBranch(scene, tree);
    for (const k of [0.15, 0.3, 1]) {
      const spots = screenLabels(l, { k, tx: 0, ty: 0 });
      expect(spots).toHaveLength(l.labels.length);
      const shown = spots.filter((s) => !s.hidden);
      expect(shown.length).toBeGreaterThan(0);
      for (const s of shown) expect(s.label.font * k * s.s).toBeGreaterThanOrEqual(LABEL_MIN_PX - 1e-9);
      for (let i = 0; i < shown.length; i++)
        for (let j = i + 1; j < shown.length; j++) {
          const a = shown[i];
          const b = shown[j];
          expect(a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h).toBe(false);
        }
      // 가장 변경이 많은 곁가지의 이름표는 언제나 보인다
      const top = [...l.labels].filter((a) => a.kind !== "mini").sort((a, b) => Number(b.count.replace(/,/g, "")) - Number(a.count.replace(/,/g, "")))[0];
      expect(spots.find((s) => s.label === top)!.hidden).toBe(false);
    }
  });
});
