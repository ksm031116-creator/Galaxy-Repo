// 2차원 계층 보기(FR44)의 배치 계산: 원 채우기(circle packing). three.js 도 DOM 도 쓰지 않는 순수 계산이고,
// 같은 입력이면 언제나 같은 결과가 나온다(난수 없음). d3-hierarchy 는 쓰지 않고 직접 만들었다.
//  - 카테고리는 parent_id 로 중첩된 원, 자료는 자기 카테고리 원 안의 작은 점이다.
//  - 점의 색·밝기·크기는 3차원 은하와 같은 규칙(palette.ts)을 쓴다.
import { PENDING_BRIGHTNESS, PENDING_COLOR, PENDING_SIZE, brightnessForAge, colorForIndex, recencyTier, sizeForTier } from "./palette";
import type { Galaxy } from "./types";

export type PackKind = "root" | "category" | "pending" | "star";

export interface PackNode {
  /** 화면 안에서 겹치지 않는 이름: root, c3, pending, s12 */
  key: string;
  kind: PackKind;
  /** 카테고리 번호 또는 자료 번호. root 와 pending 은 -1 */
  id: number;
  name: string;
  /** 색 번호. 처리 중 묶음과 색이 없는 것은 null(은회색) */
  colorIndex: number | null;
  /** 카테고리 깊이(root = -1, 최상위 카테고리 = 0) */
  depth: number;
  /** 모두 같은 좌표계(root 의 중심이 원점)의 절대 위치 */
  x: number;
  y: number;
  r: number;
  children: PackNode[];
  /** kind 가 star 일 때만 */
  star?: { title: string; categoryId: number; createdAt: string; status: string; pending: boolean; brightness: number; color: string };
}

export interface Circle {
  x: number;
  y: number;
  r: number;
}

/** 점 하나의 반지름 기준(가장 큰 점 = 1). 3차원 은하의 크기 단계(11, 9, 7, 5.5px)와 같은 비율이다. */
const DOT_UNIT = 11;
const DOT_GAP = 0.3;
const CATEGORY_PAD = 0.9;
const EMPTY_RADIUS = 2.4;

/**
 * 반지름 목록을 받아 서로 겹치지 않는 중심 위치를 돌려준다. 큰 것부터 중심 가까이에 놓고,
 * 나선을 따라 처음으로 비어 있는 자리를 고른다(같은 입력이면 같은 결과).
 */
export function packCircles(radii: readonly number[]): { x: number; y: number }[] {
  const n = radii.length;
  const out: { x: number; y: number }[] = new Array(n);
  if (n === 0) return out;
  const order = radii.map((r, i) => i).sort((a, b) => radii[b] - radii[a] || a - b);
  const minR = Math.max(1e-6, Math.min(...radii));
  const maxR = Math.max(...radii);
  const step = Math.max(minR * 0.45, 1e-4);
  const cell = 2 * maxR + 1e-6;
  const grid = new Map<string, number[]>();
  const key = (cx: number, cy: number) => `${cx},${cy}`;
  const placed: number[] = [];
  const GOLDEN = Math.PI * (3 - Math.sqrt(5));

  const collides = (x: number, y: number, r: number): boolean => {
    const cx = Math.floor(x / cell);
    const cy = Math.floor(y / cell);
    for (let dx = -1; dx <= 1; dx++) {
      for (let dy = -1; dy <= 1; dy++) {
        const list = grid.get(key(cx + dx, cy + dy));
        if (!list) continue;
        for (const j of list) {
          const need = r + radii[j];
          const ddx = x - out[j].x;
          const ddy = y - out[j].y;
          if (ddx * ddx + ddy * ddy < need * need - 1e-9) return true;
        }
      }
    }
    return false;
  };

  let startT = 0;
  for (const i of order) {
    const r = radii[i];
    let t = placed.length === 0 ? 0 : Math.max(0, startT - 40);
    for (;;) {
      const rho = step * Math.sqrt(t);
      const x = rho * Math.cos(t * GOLDEN);
      const y = rho * Math.sin(t * GOLDEN);
      if (!collides(x, y, r)) {
        out[i] = { x, y };
        startT = t;
        break;
      }
      t++;
    }
    const k = key(Math.floor(out[i].x / cell), Math.floor(out[i].y / cell));
    const list = grid.get(k);
    if (list) list.push(i);
    else grid.set(k, [i]);
    placed.push(i);
  }
  return out;
}

/** 원들을 모두 감싸는 거의 가장 작은 원(반복해서 중심을 옮기는 방식. 같은 입력이면 같은 결과) */
export function enclosingCircle(circles: readonly Circle[]): Circle {
  if (circles.length === 0) return { x: 0, y: 0, r: 0 };
  if (circles.length === 1) return { ...circles[0] };
  let cx = 0;
  let cy = 0;
  for (const c of circles) {
    cx += c.x;
    cy += c.y;
  }
  cx /= circles.length;
  cy /= circles.length;
  for (let k = 1; k <= 300; k++) {
    let far = circles[0];
    let farD = -1;
    for (const c of circles) {
      const d = Math.hypot(c.x - cx, c.y - cy) + c.r;
      if (d > farD) {
        farD = d;
        far = c;
      }
    }
    if (Math.hypot(far.x - cx, far.y - cy) < 1e-12) break;
    // 가장 먼 원 쪽으로 점점 작게 옮긴다
    cx += (far.x - cx) / (k + 1);
    cy += (far.y - cy) / (k + 1);
  }
  let r = 0;
  for (const c of circles) r = Math.max(r, Math.hypot(c.x - cx, c.y - cy) + c.r);
  return { x: cx, y: cy, r };
}

/**
 * 배치하는 동안 자식의 x, y 는 "부모 원의 중심 기준"이다. 마지막에 finalize 가 절대 좌표로 바꾼다.
 * 원 안의 내용물(자식 원들)을 놓고, 그것을 감싸는 원의 반지름을 돌려준다.
 */
function layoutContent(items: PackNode[], pad: number): { r: number } {
  if (items.length === 0) return { r: EMPTY_RADIUS };
  const centers = packCircles(items.map((c) => c.r + pad));
  const circles: Circle[] = items.map((c, i) => ({ x: centers[i].x, y: centers[i].y, r: c.r + pad }));
  const enc = enclosingCircle(circles);
  items.forEach((c, i) => {
    c.x = centers[i].x - enc.x;
    c.y = centers[i].y - enc.y;
  });
  return { r: enc.r + pad };
}

function dotNode(star: Galaxy["stars"][number], colorIndex: number | null, nowMs: number, pending: boolean): PackNode {
  const age = nowMs - Date.parse(star.created_at);
  const size = pending ? PENDING_SIZE : sizeForTier(recencyTier(age));
  return {
    key: `s${star.document_id}`,
    kind: "star",
    id: star.document_id,
    name: star.title,
    colorIndex,
    depth: 0,
    x: 0,
    y: 0,
    r: size / DOT_UNIT,
    children: [],
    star: {
      title: star.title,
      categoryId: star.category_id,
      createdAt: star.created_at,
      status: star.status,
      pending,
      brightness: pending ? PENDING_BRIGHTNESS : brightnessForAge(age),
      color: pending || colorIndex === null ? PENDING_COLOR : colorForIndex(colorIndex),
    },
  };
}

/** 점들을 한 덩어리로 놓는다(새 자료가 중심 쪽). 덩어리 자체가 하나의 원이 된다. */
function dotCluster(dots: PackNode[]): PackNode | null {
  if (dots.length === 0) return null;
  const sorted = [...dots].sort((a, b) => b.star!.createdAt.localeCompare(a.star!.createdAt) || a.id - b.id);
  const centers = packCircles(sorted.map((d) => d.r + DOT_GAP / 2));
  const circles: Circle[] = sorted.map((d, i) => ({ x: centers[i].x, y: centers[i].y, r: d.r + DOT_GAP / 2 }));
  const enc = enclosingCircle(circles);
  sorted.forEach((d, i) => {
    d.x = centers[i].x - enc.x;
    d.y = centers[i].y - enc.y;
  });
  return { key: "", kind: "category", id: -2, name: "", colorIndex: null, depth: 0, x: 0, y: 0, r: enc.r + DOT_GAP / 2, children: sorted };
}

/**
 * 은하 자료를 원 채우기 배치로 바꾼다. 처리 중인 별(pending)과 알 수 없는 카테고리의 별은
 * "처리 중" 묶음 하나에 모은다(3차원에서 먼 고리에 놓이는 것과 같은 뜻).
 */
export function packGalaxy(galaxy: Galaxy, nowMs: number): PackNode {
  const cats = new Map(galaxy.categories.map((c) => [c.id, c]));
  const kids = new Map<number | null, number[]>();
  for (const c of galaxy.categories) {
    const parent = c.parent_id !== null && cats.has(c.parent_id) && c.parent_id !== c.id ? c.parent_id : null;
    const list = kids.get(parent);
    if (list) list.push(c.id);
    else kids.set(parent, [c.id]);
  }
  const dotsOf = new Map<number, PackNode[]>();
  const pendingDots: PackNode[] = [];
  for (const s of galaxy.stars) {
    const cat = cats.get(s.category_id);
    if (s.pending || !cat) pendingDots.push(dotNode(s, null, nowMs, true));
    else {
      const list = dotsOf.get(cat.id);
      const dot = dotNode(s, cat.color_index, nowMs, false);
      if (list) list.push(dot);
      else dotsOf.set(cat.id, [dot]);
    }
  }

  const seen = new Set<number>();
  const build = (id: number, depth: number): PackNode => {
    seen.add(id);
    const c = cats.get(id)!;
    const items: PackNode[] = [];
    for (const kid of kids.get(id) ?? []) if (!seen.has(kid)) items.push(build(kid, depth + 1));
    const cluster = dotCluster(dotsOf.get(id) ?? []);
    if (cluster) items.push(cluster);
    const { r } = layoutContent(items, CATEGORY_PAD);
    // 점 덩어리는 원으로 보이지 않으므로, 덩어리의 점들을 카테고리의 직접 자식으로 올린다
    const children = items.flatMap((it) => (it.id === -2 ? flatten(it) : [it]));
    return { key: `c${c.id}`, kind: "category", id: c.id, name: c.name, colorIndex: c.color_index, depth, x: 0, y: 0, r, children };
  };

  const rootItems: PackNode[] = [];
  for (const id of kids.get(null) ?? []) if (!seen.has(id)) rootItems.push(build(id, 0));
  // 순환(서로를 부모로 가리키는) 카테고리가 있어도 모두 한 번씩 보이게 한다
  for (const c of galaxy.categories) if (!seen.has(c.id)) rootItems.push(build(c.id, 0));
  const pendingCluster = dotCluster(pendingDots);
  if (pendingCluster) {
    const { r } = layoutContent([pendingCluster], CATEGORY_PAD);
    rootItems.push({
      key: "pending",
      kind: "pending",
      id: -1,
      name: "",
      colorIndex: null,
      depth: 0,
      x: 0,
      y: 0,
      r,
      children: flatten(pendingCluster),
    });
  }
  const { r } = layoutContent(rootItems, 1);
  const root: PackNode = { key: "root", kind: "root", id: -1, name: "", colorIndex: null, depth: -1, x: 0, y: 0, r, children: rootItems };
  return finalize(root);
}

/** 점 덩어리를 없애고, 점들을 덩어리가 놓인 자리만큼 옮겨 바로 윗 원의 자식으로 만든다 */
function flatten(cluster: PackNode): PackNode[] {
  for (const d of cluster.children) {
    d.x += cluster.x;
    d.y += cluster.y;
  }
  return cluster.children;
}

/**
 * layoutContent 는 자식을 "부모 중심 기준"으로 두므로, 마지막에 root 부터 내려가며 절대 위치로 바꾼다.
 * (자식 위치에 부모 위치를 더한다.) 이 함수를 지난 뒤의 x, y 가 화면 좌표다.
 */
function finalize(root: PackNode): PackNode {
  const walk = (n: PackNode, ox: number, oy: number) => {
    n.x += ox;
    n.y += oy;
    for (const c of n.children) walk(c, n.x, n.y);
  };
  for (const c of root.children) walk(c, 0, 0);
  return root;
}

export function findNode(root: PackNode, key: string): PackNode | null {
  if (root.key === key) return root;
  for (const c of root.children) {
    if (c.kind === "star") {
      if (c.key === key) return c;
      continue;
    }
    const hit = findNode(c, key);
    if (hit) return hit;
  }
  return null;
}

/** root 에서 key 까지의 길(처음이 root) */
export function pathTo(root: PackNode, key: string): PackNode[] {
  if (root.key === key) return [root];
  for (const c of root.children) {
    const sub = pathTo(c, key);
    if (sub.length) return [root, ...sub];
  }
  return [];
}

export interface ViewBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** 원 하나가 화면(가로세로 비율 aspect)에 꽉 차게 보이는 SVG viewBox */
export function viewBoxFor(circle: Circle, aspect: number, margin = 1.06): ViewBox {
  const a = Number.isFinite(aspect) && aspect > 0 ? aspect : 1;
  const half = circle.r * margin;
  const w = a >= 1 ? 2 * half * a : 2 * half;
  const h = a >= 1 ? 2 * half : (2 * half) / a;
  return { x: circle.x - w / 2, y: circle.y - h / 2, w, h };
}

/** 여러 노드를 모두 품은 가장 안쪽 카테고리(없으면 root)의 key. 검색 결과를 한꺼번에 보여 줄 때 쓴다. */
export function commonAncestorKey(root: PackNode, keys: readonly string[]): string {
  const paths = keys.map((k) => pathTo(root, k)).filter((p) => p.length > 0);
  if (paths.length === 0) return root.key;
  let best = root.key;
  for (let i = 0; ; i++) {
    const first = paths[0][i];
    // 점 자신이 아니라 그것을 담은 카테고리까지만 본다
    if (!first || first.kind === "star" || !paths.every((p) => p[i] && p[i].key === first.key)) break;
    best = first.key;
  }
  return best;
}

/** 모든 점(별) 노드 */
export function allDots(root: PackNode): PackNode[] {
  const out: PackNode[] = [];
  const walk = (n: PackNode) => {
    for (const c of n.children) {
      if (c.kind === "star") out.push(c);
      else walk(c);
    }
  };
  walk(root);
  return out;
}

/** 점이 어느 카테고리 원 안에 있는지: 가장 가까운 윗 원의 key */
export function parentKeyOf(root: PackNode, dotKey: string): string | null {
  const p = pathTo(root, dotKey);
  return p.length >= 2 ? p[p.length - 2].key : null;
}
