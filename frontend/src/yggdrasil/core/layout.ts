// 가지 확대 화면의 배치(순수 계산). 같은 입력이면 언제나 같은 그림이 나오고, 화면·시간·무작위에 기대지 않는다.
//
// 이 화면은 "카테고리 하나를 골랐을 때 그 가지를 크게 본 모습"이다(2026-12-01 다시 만듦. 직전의 부채꼴은
// 겹침은 없었지만 줄기 꼭대기 한 점에서 모두 뻗어 나무로 보이지 않았다).
//  - 갈래: 원가지(고른 카테고리, 화면 아래 밖에서 들어온다) -> 곁가지(서버의 branches = 바로 아래 카테고리)
//    -> 그 아래 카테고리 단계마다 가지(document.category_path 에서 곁가지 이름 다음 단계) -> 자료 가지(잔가지, 마디가 놓인다).
//  - 갈림: 한 가지의 자식들을 아래에서부터 하나씩 떼어 낸다. 갈림마다 "옆으로 나가는 가지 하나 + 계속 이어지는 가지"로
//    나뉘고, 옆 가지는 좌우를 번갈아 간다. 무게(그 너머의 자료 수)가 큰 쪽이 덜 꺾인다. 마지막 자식이 가지 끝을 잇는다.
//    자식 순서: 아래 카테고리 가지(자료 많은 순)가 밑동 쪽, 자료 가지(자료 번호 순)가 끝 쪽.
//    한 가지에 바로 달린 자료가 8개를 넘으면 자료 번호 순으로 5개 안팎씩 이름 없는 잔가지 묶음으로 한 번 더 가른다
//    (안 그러면 한 줄기에 자료 가지 40개가 빗살처럼 늘어선다).
//  - 간격(겹치지 않음): 위에서 아래로가 아니라 "끝에서 밑동으로" 조립한다. 갈림마다 옆 가지를 붙인 뒤, 그 위쪽 전체를
//    이어지는 방향으로 5px 씩 밀어 올려 옆 가지와 닿지 않는 가장 가까운 자리를 찾는다(선분 사이 거리 검사:
//    자료 가지끼리 TWIG_GAP=18px, 자료 가지와 큰 가지는 굵기 반 + 9px, 큰 가지끼리는 굵기 반씩 + 4px).
//    갈림 사이는 최소 원가지 60 / 아래 가지 40 / 자료 가지 24px 띄운다(붙으면 작은 가지가 빗자루처럼 보인다).
//    검사는 마지막에 닿은 짝을 먼저 보고, 둘레 상자로 닿을 수 없는 선분을 걸러 자료 80개도 0.1초 안에 끝난다.
//  - 처짐 없음: 모든 방향은 위쪽에서 ±80° 안. 옆 가지 안의 모든 방향 범위는 "이어지는 가지의 방향"을 넘지 않게
//    좁혀 주어(옆 가지가 이어지는 가지를 가로지르지 않는다), 자료 가지는 90px 마다 위쪽으로 조금씩 휜다.
//  - 마디: 자료 가지 밑동에서 NODE_START + (seq-1)*NODE_STEP. 변경이 늘면 끝에 마디가 하나 더 붙는다.
//    가지가 길어지면 그 위쪽이 조금 밀려 올라갈 수 있지만, 모든 가지의 방향·순서·좌우는 그대로다(각도는 자료 수로만 정한다).
//  - 굵기: 그 너머에 달린 자료 수 n 에 따라 1.4 + 2*sqrt(n)(밑동이 굵고 끝이 가늘다).
import type { Commit, YggTree, YggTreeDocument } from "../../shared/api/types";

export interface Pt {
  x: number;
  y: number;
}

export const NODE_START = 34;
export const NODE_STEP = 15;
/** 어떤 가지도 위쪽에서 이 각(도)보다 눕지 않는다 */
export const MAX_HEADING = 80;
export const MAX_ROOTS = 24;

const DEG = Math.PI / 180;
const LIM_LAT = MAX_HEADING * DEG;
/** 이어지는 가지는 이보다 눕지 않는다 */
const LIM_LEAD = 64 * DEG;
/** 자료 가지 밑동 줄기(첫 마디 앞) */
const STEM = 26;
/** 자료 가지끼리 떨어지는 최소 거리 */
const TWIG_GAP = 18;
/** 옆 가지가 꺾이는 각(도): 아래 카테고리 가지 / 자료 가지 */
const LIMB_ANGLE = 52;
const TWIG_ANGLE = 28;
/** 자료 가지가 90px 마다 위쪽으로 휘는 정도(방향 * BEND) */
const BEND = 0.95;
const TWIG_STEP = 90;
/** 원가지 밑동 길이, 화면 아래 밖으로 이어지는 길이 */
const TRUNK_BASE = 170;
const TRUNK_BELOW = 600;
const PUSH_STEP = 5;
const PUSH_MAX = 8000;
/** 한 가지에 바로 달린 자료가 이보다 많으면 CHUNK_SIZE 개 안팎씩 이름 없는 잔가지 묶음으로 나눈다 */
const CHUNK_OVER = 8;
const CHUNK_SIZE = 5;
/** 이어지는 가지를 따라 다음 갈림까지의 최소 거리: 원가지 / 아래 가지가 갈라질 때 / 자료 가지가 갈라질 때 */
const MIN_FORK_TRUNK = 60;
const MIN_FORK_LIMB = 40;
const MIN_FORK_TWIG = 24;

export interface LaidNode {
  commit: Commit;
  x: number;
  y: number;
  /** 가지 시작에서 잰 거리 */
  s: number;
}

export interface LaidBranch {
  documentId: number;
  title: string;
  categoryId: number;
  path: Pt[];
  length: number;
  nodes: LaidNode[];
  twigs: Pt[][];
  /** 빛 흐름의 위상(0~1), 자료 번호에서 정해진다 */
  phase: number;
  width: number;
}

/** 곁가지(서버의 branches 하나 = 고른 카테고리의 바로 아래 카테고리) */
export interface LaidBough {
  categoryId: number;
  name: string;
  colorIndex: number;
  /** 원가지에 붙는 자리부터 */
  path: Pt[];
  /** path 의 꼭짓점마다 굵기(px) */
  widths: number[];
  /** 이름표 자리: 곁가지가 처음 갈라지는 곳 */
  tip: Pt;
  /** 붙는 자리에서의 방향: 위쪽(0)에서 잰 각도(라디안). 오른쪽이 +. */
  angle: number;
  /** 그 아래 자료 수 */
  documents: number;
}

/** 곁가지 아래의 가지(카테고리 단계) */
export interface LaidLimb {
  /** 속한 곁가지 */
  categoryId: number;
  name: string;
  /** 곁가지가 1, 그 아래가 2, 3 ... */
  depth: number;
  path: Pt[];
  widths: number[];
}

export interface TreeLayout {
  /** 원가지: 화면 아래 밖(첫 점)에서 들어와 위로 */
  trunk: Pt[];
  trunkWidths: number[];
  boughs: LaidBough[];
  limbs: LaidLimb[];
  branches: LaidBranch[];
  nodeCount: number;
  /** 처음 보기 범위. 원가지의 화면 아래 밖 부분은 넣지 않는다(밑동 (0,0)이 아래 끝) */
  bounds: { minX: number; minY: number; maxX: number; maxY: number };
}

/** 정수에서 0~1 의 고정된 값(32비트 혼합). */
export function hash01(n: number, salt = 0): number {
  let h = (Math.imul(n | 0, 0x9e3779b1) ^ Math.imul(salt + 0x85ebca6b, 0xc2b2ae35)) >>> 0;
  h ^= h >>> 15;
  h = Math.imul(h, 0x2c1b3c6d) >>> 0;
  h ^= h >>> 12;
  h = Math.imul(h, 0x297a2d39) >>> 0;
  h ^= h >>> 15;
  return (h >>> 0) / 4294967296;
}

/** 일정하게 휘는 호 위의 점. 각도는 위쪽에서 잰 값(오른쪽 +), 화면 y 는 아래가 +. */
export function arcPoint(origin: Pt, heading: number, curvature: number, s: number): Pt {
  if (Math.abs(curvature) < 1e-7) return { x: origin.x + Math.sin(heading) * s, y: origin.y - Math.cos(heading) * s };
  const th = heading + curvature * s;
  return { x: origin.x + (Math.cos(heading) - Math.cos(th)) / curvature, y: origin.y - (Math.sin(th) - Math.sin(heading)) / curvature };
}

/** 저장 객체 수에 따른 뿌리 가닥 수(최대 24). 첫 화면(큰 나무)이 쓴다 */
export function rootCount(objects: number): number {
  return Math.min(MAX_ROOTS, 6 + Math.floor(Math.sqrt(Math.max(0, objects))));
}

/** 그 너머에 자료 n 개가 달린 가지의 굵기 */
export function limbWidth(docs: number): number {
  return 1.4 + 2 * Math.sqrt(docs);
}

// ---- 가지 구조 ----

interface LeafSpec {
  kind: "leaf";
  doc: YggTreeDocument;
  categoryId: number;
  /** 마디 자리 수(가장 큰 seq) */
  n: number;
  uid: number;
  docs: 1;
}

interface LimbSpec {
  kind: "limb";
  name: string;
  categoryId: number;
  /** 0 원가지, 1 곁가지, 2.. 그 아래 */
  depth: number;
  colorIndex: number;
  kids: Spec[];
  uid: number;
  docs: number;
}

type Spec = LeafSpec | LimbSpec;

function nameKey(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (Math.imul(h, 31) + s.charCodeAt(i)) | 0;
  return h;
}

/** 자료들을 path 의 다음 단계(at 번째)로 묶어 가지를 만든다 */
function limbSpec(name: string, categoryId: number, depth: number, colorIndex: number, items: Array<{ doc: YggTreeDocument; rest: string[] }>): LimbSpec {
  const groups = new Map<string, Array<{ doc: YggTreeDocument; rest: string[] }>>();
  const leaves: LeafSpec[] = [];
  for (const it of items) {
    if (it.rest.length === 0) {
      const n = it.doc.commits.reduce((m, c) => Math.max(m, c.seq), Math.max(1, it.doc.total_commits));
      leaves.push({ kind: "leaf", doc: it.doc, categoryId, n, uid: it.doc.document.id * 31 + 7, docs: 1 });
    } else {
      const g = groups.get(it.rest[0]) ?? [];
      g.push({ doc: it.doc, rest: it.rest.slice(1) });
      groups.set(it.rest[0], g);
    }
  }
  const limbs = [...groups].map(([sub, g]) => limbSpec(sub, categoryId, depth + 1, colorIndex, g));
  // 아래 카테고리 가지(자료 많은 순)가 밑동 쪽, 자료 가지(자료 번호 순)가 끝 쪽
  limbs.sort((a, b) => b.docs - a.docs || a.uid - b.uid);
  leaves.sort((a, b) => a.doc.document.id - b.doc.document.id);
  let kids: Spec[] = [...limbs, ...leaves];
  // 바로 달린 자료가 많으면 한 줄기에 빗살처럼 늘어서므로, 자료 번호 순으로 몇 개씩 이름 없는 잔가지 묶음으로 한 번 더 갈라 준다
  if (leaves.length > CHUNK_OVER) {
    const parts = Math.ceil(leaves.length / CHUNK_SIZE);
    const chunks: LimbSpec[] = [];
    for (let p = 0; p < parts; p++) {
      const part = leaves.slice(Math.floor((p * leaves.length) / parts), Math.floor(((p + 1) * leaves.length) / parts));
      chunks.push({ kind: "limb", name: "", categoryId, depth: depth + 1, colorIndex, kids: part, uid: (part[0].uid * 7 + depth) >>> 0, docs: part.length });
    }
    kids = [...limbs, ...chunks];
  }
  const docs = kids.reduce((s, k) => s + k.docs, 0);
  return { kind: "limb", name, categoryId, depth, colorIndex, kids, uid: (Math.imul(categoryId, 977) ^ Math.imul(nameKey(name), 131) ^ depth) >>> 0, docs };
}

/** 고른 카테고리 아래의 단계: path 에서 곁가지 이름 다음부터 */
function restOf(doc: YggTreeDocument, boughName: string): string[] {
  const path = doc.document.category_path;
  const at = path.indexOf(boughName);
  return at < 0 ? [] : path.slice(at + 1);
}

// ---- 모양(조립 중인 조각) ----

interface ShapeTwig {
  leaf: LeafSpec;
  pts: number[][];
}
interface ShapeLim {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  w: number;
  owner: LimbSpec;
  /** 가지 안의 순서: -1 밑동, 0.. 갈림마다 */
  k: number;
}
interface Shape {
  tw: ShapeTwig[];
  lim: ShapeLim[];
}

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const ux = (h: number) => Math.sin(h);
const uy = (h: number) => -Math.cos(h);

function buildTwig(leaf: LeafSpec, h: number, lo: number, hi: number): Shape {
  const total = NODE_START + (leaf.n - 1) * NODE_STEP + 6;
  const pts: number[][] = [[0, 0]];
  let x = ux(h) * STEM;
  let y = uy(h) * STEM;
  let s = STEM;
  let hh = h;
  pts.push([x, y]);
  while (s < total - 0.01) {
    const step = Math.min(TWIG_STEP, total - s);
    hh = clamp(clamp(hh * BEND, Math.min(lo, hh), Math.max(hi, hh)), lo, hi);
    x += ux(hh) * step;
    y += uy(hh) * step;
    s += step;
    pts.push([x, y]);
  }
  return { tw: [{ leaf, pts }], lim: [] };
}

function translate(sh: Shape, dx: number, dy: number) {
  for (const t of sh.tw)
    for (const p of t.pts) {
      p[0] += dx;
      p[1] += dy;
    }
  for (const l of sh.lim) {
    l.x1 += dx;
    l.y1 += dy;
    l.x2 += dx;
    l.y2 += dy;
  }
}

/** 자료 가지 선분(밑동 줄기는 붙는 축에 닿아 있으므로 뺀다): [x1,y1,x2,y2]... */
function flatT(sh: Shape): number[] {
  const out: number[] = [];
  for (const t of sh.tw) for (let i = 1; i < t.pts.length - 1; i++) out.push(t.pts[i][0], t.pts[i][1], t.pts[i + 1][0], t.pts[i + 1][1]);
  return out;
}
function flatL(sh: Shape): number[] {
  const out: number[] = [];
  for (const l of sh.lim) out.push(l.x1, l.y1, l.x2, l.y2, l.w);
  return out;
}

function pd2(px: number, py: number, ax: number, ay: number, bx: number, by: number): number {
  const vx = bx - ax;
  const vy = by - ay;
  const l = vx * vx + vy * vy;
  const t = clamp(l ? ((px - ax) * vx + (py - ay) * vy) / l : 0, 0, 1);
  const qx = ax + t * vx - px;
  const qy = ay + t * vy - py;
  return qx * qx + qy * qy;
}

/** 두 선분 사이 거리가 thr 보다 가까운가(엇갈리면 0) */
function near(ax: number, ay: number, bx: number, by: number, cx: number, cy: number, dx: number, dy: number, thr: number): boolean {
  if (Math.min(ax, bx) - thr > Math.max(cx, dx) || Math.max(ax, bx) + thr < Math.min(cx, dx)) return false;
  if (Math.min(ay, by) - thr > Math.max(cy, dy) || Math.max(ay, by) + thr < Math.min(cy, dy)) return false;
  const o1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
  const o2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax);
  const o3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx);
  const o4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx);
  if (((o1 > 0 && o2 < 0) || (o1 < 0 && o2 > 0)) && ((o3 > 0 && o4 < 0) || (o3 < 0 && o4 > 0))) return true;
  const t2 = thr * thr;
  return pd2(ax, ay, cx, cy, dx, dy) < t2 || pd2(bx, by, cx, cy, dx, dy) < t2 || pd2(cx, cy, ax, ay, bx, by) < t2 || pd2(dx, dy, ax, ay, bx, by) < t2;
}

/** 선분 목록(stride 개씩)의 둘레 상자 */
function boxOf(list: number[], stride: number): [number, number, number, number] {
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (let i = 0; i < list.length; i += stride) {
    x0 = Math.min(x0, list[i], list[i + 2]);
    x1 = Math.max(x1, list[i], list[i + 2]);
    y0 = Math.min(y0, list[i + 1], list[i + 3]);
    y1 = Math.max(y1, list[i + 1], list[i + 3]);
  }
  return [x0, y0, x1, y1];
}

/**
 * 옆 가지(c)와 위쪽(r)이 닿는지 보는 도구. 위쪽을 (dx,dy) 만큼 밀어 올린 상태에서 검사한다.
 * leadW > 0 이면 옆 가지가 이어지는 줄기 (0,0)-(dx,dy) 와도 떨어져야 한다.
 * 밀어 올리는 동안 같은 짝이 계속 닿는 일이 많으므로, 마지막에 닿은 짝을 먼저 본다.
 */
function collider(cT: number[], cL: number[], rT: number[], rL: number[], leadW: number) {
  const PAD = 9 + 40; // 가장 큰 거리 기준(가지 굵기 반 포함)의 넉넉한 값
  const cb = boxOf([...cT, ...cL.filter((_, i) => i % 5 !== 4)], 4);
  const rb = boxOf([...rT, ...rL.filter((_, i) => i % 5 !== 4)], 4);
  let hk = -1;
  let hi = 0;
  let hj = 0;
  // 짝 종류 k: 0 자료-자료, 1 자료-큰 가지, 2 자료-이어지는 줄기, 3 큰 가지-자료, 4 큰 가지-큰 가지
  const pair = (k: number, i: number, j: number, dx: number, dy: number): boolean => {
    if (k === 0) return near(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], rT[j] + dx, rT[j + 1] + dy, rT[j + 2] + dx, rT[j + 3] + dy, TWIG_GAP);
    if (k === 1) return near(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], rL[j] + dx, rL[j + 1] + dy, rL[j + 2] + dx, rL[j + 3] + dy, 9 + rL[j + 4] / 2);
    if (k === 2) return near(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], 0, 0, dx, dy, 5 + leadW / 2);
    if (k === 3) return near(cL[i], cL[i + 1], cL[i + 2], cL[i + 3], rT[j] + dx, rT[j + 1] + dy, rT[j + 2] + dx, rT[j + 3] + dy, 9 + cL[i + 4] / 2);
    return near(cL[i], cL[i + 1], cL[i + 2], cL[i + 3], rL[j] + dx, rL[j + 1] + dy, rL[j + 2] + dx, rL[j + 3] + dy, (cL[i + 4] + rL[j + 4]) / 2 + 4);
  };
  const hit = (k: number, i: number, j: number) => {
    hk = k;
    hi = i;
    hj = j;
    return true;
  };
  return (dx: number, dy: number): boolean => {
    if (hk >= 0 && pair(hk, hi, hj, dx, dy)) return true;
    // 이어지는 줄기는 밀수록 길어지므로 상자 검사와 따로 본다
    if (leadW > 0) for (let i = 0; i < cT.length; i += 4) if (pair(2, i, 0, dx, dy)) return hit(2, i, 0);
    if (cb[0] - PAD > rb[2] + dx || cb[2] + PAD < rb[0] + dx || cb[1] - PAD > rb[3] + dy || cb[3] + PAD < rb[1] + dy) return false;
    // 상대 쪽 둘레 상자에 닿을 수 있는 선분만 골라 짝을 맞춘다
    const out = (x0: number, y0: number, x1: number, y1: number, b: number[], ox: number, oy: number) =>
      Math.min(x0, x1) - PAD > b[2] + ox || Math.max(x0, x1) + PAD < b[0] + ox || Math.min(y0, y1) - PAD > b[3] + oy || Math.max(y0, y1) + PAD < b[1] + oy;
    const iT: number[] = [];
    const iL: number[] = [];
    const jT: number[] = [];
    const jL: number[] = [];
    for (let i = 0; i < cT.length; i += 4) if (!out(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], rb, dx, dy)) iT.push(i);
    for (let i = 0; i < cL.length; i += 5) if (!out(cL[i], cL[i + 1], cL[i + 2], cL[i + 3], rb, dx, dy)) iL.push(i);
    for (let j = 0; j < rT.length; j += 4) if (!out(rT[j] + dx, rT[j + 1] + dy, rT[j + 2] + dx, rT[j + 3] + dy, cb, 0, 0)) jT.push(j);
    for (let j = 0; j < rL.length; j += 5) if (!out(rL[j] + dx, rL[j + 1] + dy, rL[j + 2] + dx, rL[j + 3] + dy, cb, 0, 0)) jL.push(j);
    for (const i of iT) {
      for (const j of jT) if (pair(0, i, j, dx, dy)) return hit(0, i, j);
      for (const j of jL) if (pair(1, i, j, dx, dy)) return hit(1, i, j);
    }
    for (const i of iL) {
      for (const j of jT) if (pair(3, i, j, dx, dy)) return hit(3, i, j);
      for (const j of jL) if (pair(4, i, j, dx, dy)) return hit(4, i, j);
    }
    return false;
  };
}

interface Plan {
  c: Spec;
  /** 옆 가지 방향 */
  ch: number;
  /** 이 갈림 뒤로 이어지는 방향 */
  hn: number;
  docsAfter: number;
  lo: number;
  hi: number;
}

function buildLimb(node: LimbSpec, h0: number, lo: number, hi: number): Shape {
  const kids = node.kids;
  const n = kids.length;
  const plan: Plan[] = [];
  let h = h0;
  let remDocs = node.docs;
  const side0 = Math.abs(h0) < 1e-6 ? (hash01(node.uid, 1) < 0.5 ? -1 : 1) : Math.sign(h0);
  for (let k = 0; k < n; k++) {
    const c = kids[k];
    if (k === n - 1) {
      plan.push({ c, ch: h, hn: h, docsAfter: 0, lo, hi });
      break;
    }
    remDocs -= c.docs;
    const isLimb = c.kind === "limb";
    // 무게(자료 수)가 큰 쪽이 덜 꺾인다
    const TH = (isLimb ? LIMB_ANGLE : TWIG_ANGLE) * DEG * (0.85 + 0.3 * hash01(c.uid * 7 + 1, 2));
    const f = clamp(remDocs / (c.docs + remDocs), 0.45, 0.92);
    const aLat = TH * f;
    const aLead = (TH - aLat) * 0.9;
    const margin = (isLimb ? 12 : 8) * DEG;
    const minFork = margin + 2 * DEG;
    const room = (s: number) => (s < 0 ? h - lo : hi - h);
    let side = k % 2 === 0 ? side0 : -side0;
    if (room(side) < aLat * 0.6 && room(-side) > room(side)) side = -side;
    let ch = h + side * Math.min(aLat, Math.max(0, room(side)));
    let hn = clamp(clamp(h - side * aLead, -LIM_LEAD, LIM_LEAD) * 0.985, lo, hi);
    if ((ch - hn) * side < minFork) hn = clamp(ch - side * minFork, lo, hi);
    if ((ch - hn) * side < minFork) ch = clamp(hn + side * minFork, lo, hi);
    // 옆 가지 안의 방향은 이어지는 방향을 넘지 않는다(가로지름 없음)
    const clo = side < 0 ? lo : Math.min(hi, hn + margin);
    const chi = side < 0 ? Math.max(lo, hn - margin) : hi;
    plan.push({ c, ch: clamp(ch, clo, chi), hn, docsAfter: remDocs, lo: clo, hi: chi });
    h = hn;
  }
  let rest: Shape | null = null;
  for (let k = n - 1; k >= 0; k--) {
    const p = plan[k];
    const child = p.c.kind === "limb" ? buildLimb(p.c, p.ch, p.lo, p.hi) : buildTwig(p.c, p.ch, p.lo, p.hi);
    if (rest === null) {
      rest = child;
      continue;
    }
    const vx = ux(p.hn);
    const vy = uy(p.hn);
    const w = limbWidth(p.docsAfter);
    const cT = flatT(child);
    const cL = flatL(child);
    const rT = flatT(rest);
    const rL = flatL(rest);
    // 갈림 사이 최소 간격: 너무 붙으면 작은 가지에서 자료 가지가 한 점에서 뻗는 빗자루처럼 보인다
    let ell = node.depth === 0 ? MIN_FORK_TRUNK : p.c.kind === "limb" ? MIN_FORK_LIMB : MIN_FORK_TWIG;
    // 위쪽 전체를 이어지는 방향으로 밀어 올려 옆 가지와 닿지 않는 가장 가까운 자리
    const collides = collider(cT, cL, rT, rL, p.c.kind === "limb" ? w : -1);
    for (; ell < PUSH_MAX; ell += PUSH_STEP) if (!collides(ell * vx, ell * vy)) break;
    translate(rest, ell * vx, ell * vy);
    rest.lim.push({ x1: 0, y1: 0, x2: ell * vx, y2: ell * vy, w, owner: node, k });
    rest.tw.push(...child.tw);
    rest.lim.push(...child.lim);
  }
  const shape: Shape = rest ?? { tw: [], lim: [] };
  const base = node.depth === 0 ? TRUNK_BASE : 22 + 5 * Math.sqrt(node.docs);
  const bx = ux(h0) * base;
  const by = uy(h0) * base;
  translate(shape, bx, by);
  shape.lim.push({ x1: 0, y1: 0, x2: bx, y2: by, w: limbWidth(node.docs), owner: node, k: -1 });
  return shape;
}

/** 한 가지(owner)의 선분들을 밑동부터 이어 꺾은선으로 */
function chainOf(segs: ShapeLim[]): { path: Pt[]; widths: number[] } {
  const s = [...segs].sort((a, b) => a.k - b.k);
  const path: Pt[] = [{ x: s[0].x1, y: s[0].y1 }];
  const widths: number[] = [s[0].w];
  for (const g of s) {
    path.push({ x: g.x2, y: g.y2 });
    widths.push(g.w);
  }
  return { path, widths };
}

/** 자료 가지 꺾은선 위 거리 s 의 점 */
function along(pts: Pt[], s: number): Pt {
  let acc = 0;
  for (let i = 1; i < pts.length; i++) {
    const len = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y);
    if (s <= acc + len + 1e-9 || i === pts.length - 1) {
      const f = len > 0 ? (s - acc) / len : 0;
      return { x: pts[i - 1].x + (pts[i].x - pts[i - 1].x) * f, y: pts[i - 1].y + (pts[i].y - pts[i - 1].y) * f };
    }
    acc += len;
  }
  return pts[pts.length - 1];
}

export function layoutTree(tree: YggTree): TreeLayout {
  const branches = [...tree.branches].sort((a, b) => a.category.id - b.category.id);
  const boughSpecs = branches
    .filter((b) => b.documents.length > 0)
    .map((b) => limbSpec(b.category.name, b.category.id, 1, b.category.color_index, b.documents.map((doc) => ({ doc, rest: restOf(doc, b.category.name) }))));
  const meta = new Map(branches.map((b) => [b.category.id, b.category]));
  // 곁가지 순서: 자료 많은 것이 아래(같으면 번호 순)
  const rootKids = [...boughSpecs].sort((a, b) => b.docs - a.docs || a.categoryId - b.categoryId);
  const root: LimbSpec = { kind: "limb", name: "", categoryId: 0, depth: 0, colorIndex: 0, kids: rootKids, uid: 0x5eed, docs: rootKids.reduce((s, k) => s + k.docs, 0) };
  const shape = rootKids.length ? buildLimb(root, 0, -LIM_LAT, LIM_LAT) : { tw: [], lim: [{ x1: 0, y1: 0, x2: 0, y2: -TRUNK_BASE, w: limbWidth(0), owner: root, k: -1 }] };

  // 가지별로 선분을 모은다
  const byOwner = new Map<LimbSpec, ShapeLim[]>();
  for (const l of shape.lim) {
    const list = byOwner.get(l.owner) ?? [];
    list.push(l);
    byOwner.set(l.owner, list);
  }
  const trunkChain = chainOf(byOwner.get(root)!);
  // 화면 아래 밖에서 들어오는 부분은 아래로 갈수록 넓어진다(밑동 플레어, 맨 아래 1.9배): 막대가 아니라 줄기처럼 보이게
  const flare = [TRUNK_BELOW, 320, 160, 70].map((y) => ({ x: 0, y }));
  const flareW = flare.map((p) => trunkChain.widths[0] * (1 + 0.9 * Math.pow(p.y / TRUNK_BELOW, 0.8)));
  const trunk = [...flare, ...trunkChain.path];
  // 구간 i 는 끝 꼭짓점 i 의 굵기로 그린다. 원가지 밑동(0,0)까지의 구간은 그 바로 아래 굵기를 이어 받는다
  const trunkWidths = [flareW[0], ...flareW.slice(1), trunkChain.widths[0], ...trunkChain.widths.slice(1)];

  const boughs: LaidBough[] = [];
  const limbs: LaidLimb[] = [];
  for (const [owner, segs] of byOwner) {
    if (owner === root) continue;
    const { path, widths } = chainOf(segs);
    if (owner.depth === 1) {
      const cat = meta.get(owner.categoryId)!;
      boughs.push({
        categoryId: owner.categoryId,
        name: cat.name,
        colorIndex: cat.color_index,
        path,
        widths,
        tip: path[1],
        angle: Math.atan2(path[1].x - path[0].x, path[0].y - path[1].y),
        documents: owner.docs,
      });
    } else limbs.push({ categoryId: owner.categoryId, name: owner.name, depth: owner.depth, path, widths });
  }
  boughs.sort((a, b) => a.categoryId - b.categoryId);
  limbs.sort((a, b) => a.categoryId - b.categoryId || a.depth - b.depth || a.name.localeCompare(b.name));

  const laid: LaidBranch[] = shape.tw.map(({ leaf, pts }) => {
    const path = pts.map(([x, y]) => ({ x, y }));
    let length = 0;
    for (let i = 1; i < path.length; i++) length += Math.hypot(path[i].x - path[i - 1].x, path[i].y - path[i - 1].y);
    const nodes: LaidNode[] = leaf.doc.commits.map((commit) => {
      const s = NODE_START + (commit.seq - 1) * NODE_STEP;
      const p = along(path, s);
      return { commit, x: p.x, y: p.y, s };
    });
    const id = leaf.doc.document.id;
    return { documentId: id, title: leaf.doc.document.title, categoryId: leaf.categoryId, path, length, nodes, twigs: [], phase: hash01(id, 5), width: 1.2 };
  });
  laid.sort((a, b) => a.documentId - b.documentId);

  let minX = -60;
  let maxX = 60;
  let minY = -TRUNK_BASE;
  let maxY = 0;
  const grow = (p: Pt) => {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  };
  trunkChain.path.forEach(grow);
  boughs.forEach((b) => b.path.forEach(grow));
  limbs.forEach((b) => b.path.forEach(grow));
  laid.forEach((b) => b.path.forEach(grow));
  return { trunk, trunkWidths, boughs, limbs, branches: laid, nodeCount: laid.reduce((m, b) => m + b.nodes.length, 0), bounds: { minX, minY, maxX, maxY } };
}
