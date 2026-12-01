// 가지 화면의 배치(순수 계산). 같은 입력이면 언제나 같은 그림이 나오고, 화면·시간·무작위에 기대지 않는다.
//
// 이 화면은 "첫 화면에서 누른 그 가지를 그대로 확대한 모습"이다(2026-12-01 밤 소유자 결정. 직전의 "줄기부터 새로 선 나무"는
// "가지를 클릭했는데 가지가 나와야지 왜 나무가 나와?"로 퇴짜). 줄기·뿌리·바닥은 그리지 않는다.
//  - 원가지: 고른 카테고리 X. 화면 아래 구석 밖에서 scene.heading 쪽(위쪽 0, 오른쪽 +)으로 들어온다.
//  - 곁가지: X 의 바로 아래 카테고리(자료가 있는 것). 아래가 더 있으면 끝에 구슬(+ 둘레 작은 가지 = 그 아래 카테고리 수),
//    마지막 단계면 그 가지에 자료 잔가지(작은 마디: 간격 SMALL_STEP, 자료마다 최근 SMALL_MAX 개)와 끝에 이름표.
//    X 에 바로 든 자료는 원가지에 직접 잔가지로 단다. X 가 마지막 단계면 곁가지 없이 큰 마디(NODE_STEP)의 자료 잔가지만.
//  - 갈림: 한 가지의 자식들을 아래에서부터 하나씩 떼어 낸다. 갈림마다 "옆으로 나가는 가지 하나 + 계속 이어지는 가지"로 나뉘고,
//    옆 가지는 좌우를 번갈아 간다. 무게(원가지·곁가지는 변경 수)가 큰 쪽이 덜 꺾인다. 마지막 자식이 가지 끝을 잇는다.
//    곁가지는 변경이 많은 것이 밑동 쪽. 원가지의 갈림 방향은 카테고리 구조(overview 의 변경 수)로만 정해지므로(planKids),
//    다음 화면이 그 곁가지 방향을 그대로 이어받을 수 있다(branchScene).
//  - 간격(겹치지 않음): "끝에서 밑동으로" 조립한다. 갈림마다 옆 가지를 붙인 뒤, 그 위쪽 전체를 이어지는 방향으로
//    PUSH_STEP 씩 밀어 올려 옆 가지와 닿지 않는 가장 가까운 자리를 찾는다(선분 사이 거리 검사). 구슬·작은 가지·이름표는
//    "자리 막대(pad)"로 같이 검사해 서로, 그리고 가지·마디와 겹치지 않는다.
//  - 처짐 없음: 모든 방향은 위쪽에서 ±MAX_HEADING° 안. 옆 가지 안의 방향은 이어지는 방향을 넘지 않게 좁혀 준다.
import type { Commit, YggTree, YggTreeDocument } from "../../shared/api/types";
import { estimateText, type MeasureText } from "./overviewTree";

export interface Pt {
  x: number;
  y: number;
}

/** 마지막 단계(큰 마디): 자료 가지 밑동에서 NODE_START + i*NODE_STEP (i = 보여 주는 변경 중 순서, 보이는 첫 변경이 0) */
export const NODE_START = 34;
export const NODE_STEP = 15;
/** 곁가지의 작은 마디: 밑동에서 SMALL_START + i*SMALL_STEP, 자료마다 최근 SMALL_MAX 개 */
export const SMALL_START = 16;
export const SMALL_STEP = 8;
export const SMALL_MAX = 12;
/** 곁가지 하나에 다는 자료 수, 마지막 단계에서 다는 자료 수 */
export const SMALL_DOCS = 12;
export const BIG_DOCS = 80;
/** 어떤 가지도 위쪽에서 이 각(도)보다 눕지 않는다 */
export const MAX_HEADING = 80;
/** 원가지가 들어오는 방향의 한계(도): 언제나 아래 구석·아래 변에서 올라온다 */
export const ENTRY_LIMIT = 65;

const DEG = Math.PI / 180;
const LIM_LAT = MAX_HEADING * DEG;
const LIM_LEAD = 64 * DEG;
const LIMB_ANGLE = 52;
const TWIG_ANGLE = 28;
const BEND = 0.95;
const TWIG_STEP = 90;
const TRUNK_BASE = 150;
const TRUNK_BELOW = 700;
const PUSH_STEP = 4;
/** 갈림 사이 구간을 그릴 때 주는 완만한 굽이: 구간 길이의 BOW 배, 최대 BOW_MAX(px) */
const BOW = 0.045;
const BOW_MAX = 16;
export const bowOf = (len: number) => Math.min(BOW_MAX, BOW * len);
/** 굽이를 줄 구간의 검사 굵기 */
const segCw = (w: number, x1: number, y1: number, x2: number, y2: number) => w + 2 * bowOf(Math.hypot(x2 - x1, y2 - y1));
const PUSH_MAX = 9000;
/** 구슬 둘레·이름표를 이어지는 줄기에서도 떼어 놓으려고 밀어 보는 한도 */
const PUSH_SOFT = 700;
const CHUNK_OVER = 8;
const CHUNK_SIZE = 5;
const MIN_FORK_TRUNK = 56;
const MIN_FORK_LIMB = 36;
const MIN_FORK_TWIG = 22;

export interface LaidNode {
  commit: Commit;
  x: number;
  y: number;
  /** 가지 시작에서 잰 거리 */
  s: number;
}

/** 자료 하나의 잔가지(마디가 놓인다) */
export interface LaidBranch {
  documentId: number;
  title: string;
  categoryId: number;
  path: Pt[];
  length: number;
  nodes: LaidNode[];
  /** 빛 흐름의 위상(0~1) */
  phase: number;
  /** 보이지 않는 더 오래된 변경이 있다(밑동 쪽 선을 흐리게) */
  faded: boolean;
  /** 곁가지에 단 작은 마디 */
  small: boolean;
}

/** 곁가지 = X 의 바로 아래 카테고리 */
export interface LaidBough {
  categoryId: number;
  name: string;
  commits: number;
  /** orb: 아래가 더 있어 끝에 구슬, leaf: 마지막 단계(자료 잔가지가 달림) */
  kind: "orb" | "leaf";
  path: Pt[];
  widths: number[];
  /** 원가지에서 갈라질 때의 방향(위쪽 0, 오른쪽 +). 다음 화면의 원가지가 이 방향을 이어받는다 */
  heading: number;
  orb: { x: number; y: number; r: number } | null;
  /** 확대 움직임이 향할 곳 */
  focus: Pt;
}

/** 이름 없는 잔가지 묶음(자료가 많을 때) */
export interface LaidLimb {
  categoryId: number;
  path: Pt[];
  widths: number[];
}

/** 이름표 알약(왼쪽 위 x,y, 계산 좌표). mini 는 구슬 둘레 작은 가지의 이름 */
export interface BranchLabel {
  categoryId: number;
  kind: "orb" | "leaf" | "mini";
  text: string;
  count: string;
  nameW: number;
  font: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** 구슬 둘레 작은 가지(그 아래 카테고리 하나) */
export interface Mini {
  p: Pt;
  c: Pt;
  e: Pt;
}
/** 장식 잔가지(자료가 아니다)와 빛점 */
export interface Deco {
  p: Pt;
  c: Pt;
  e: Pt;
  w: number;
  a: number;
}
export interface Dot {
  x: number;
  y: number;
  r: number;
  a: number;
}

export interface BranchLayout {
  /** X 가 마지막 단계(곁가지 없이 큰 마디) */
  final: boolean;
  heading: number;
  /** 원가지: 화면 아래 밖(첫 점)에서 들어와 위로 */
  trunk: Pt[];
  trunkWidths: number[];
  boughs: LaidBough[];
  limbs: LaidLimb[];
  branches: LaidBranch[];
  labels: BranchLabel[];
  minis: Mini[];
  deco: Deco[];
  dots: Dot[];
  nodeCount: number;
  /** 처음 보기 범위. 원가지의 화면 밖 부분은 넣지 않는다(밑동 (0,0)이 아래 끝) */
  bounds: { minX: number; minY: number; maxX: number; maxY: number };
  /** 이름표 크기 배율(작게 보이는 큰 가지에서 글자가 읽히게) */
  unit: number;
}

/** 배치에 필요한 카테고리 구조(branchScene 이 만든다) */
export interface SceneKidInput {
  id: number;
  name: string;
  commits: number;
  /** 아래 카테고리(자료가 있는 것)의 이름. 비었으면 마지막 단계 */
  grand: string[];
}
export interface SceneInput {
  id: number;
  heading: number;
  kids: SceneKidInput[];
  directCommits: number;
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

/** 원가지·곁가지 굵기: 그 가지의 변경 수 */
export function boughWidth(commits: number): number {
  return 1.2 + 3.4 * Math.log10(1 + Math.max(0, commits));
}
const chunkWidth = (commits: number) => 1.1 + 1.6 * Math.log10(1 + Math.max(0, commits));
export const catUid = (id: number) => (Math.imul(id, 977) ^ 0x5bd1e995) >>> 0;
const fmt = (n: number) => Math.max(0, Math.round(n)).toLocaleString("en-US");
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const ux = (h: number) => Math.sin(h);
const uy = (h: number) => -Math.cos(h);

// ---- 갈림 방향 ----

export interface PlanItem {
  uid: number;
  wt: number;
  /** 가지(곁가지·묶음)면 크게, 자료 잔가지면 작게 꺾인다 */
  limb: boolean;
  /** 이름 없는 묶음: 각도에 번호에서 정해지는 흔들림을 더 크게 준다(빗살처럼 같은 각도로 서지 않게) */
  wild?: boolean;
}
interface PlanStep {
  /** 옆 가지 방향 */
  ch: number;
  /** 이 갈림 뒤로 이어지는 방향 */
  hn: number;
  wtAfter: number;
  lo: number;
  hi: number;
}

/** 자식들의 갈림 방향(아래에서부터). 무게가 큰 쪽이 덜 꺾이고, 옆 가지는 좌우를 번갈아 간다. 마지막 자식이 가지를 잇는다 */
export function planKids(items: PlanItem[], h0: number, lo: number, hi: number, uid: number): PlanStep[] {
  const out: PlanStep[] = [];
  let h = h0;
  let rem = items.reduce((s, k) => s + k.wt, 0);
  const side0 = Math.abs(h0) < 1e-6 ? (hash01(uid, 1) < 0.5 ? -1 : 1) : Math.sign(h0);
  for (let k = 0; k < items.length; k++) {
    const c = items[k];
    if (k === items.length - 1) {
      out.push({ ch: h, hn: h, wtAfter: 0, lo, hi });
      break;
    }
    rem -= c.wt;
    const TH = (c.limb ? LIMB_ANGLE : TWIG_ANGLE) * DEG * (c.wild ? 0.6 + 0.8 * hash01(c.uid * 7 + 1, 2) : 0.85 + 0.3 * hash01(c.uid * 7 + 1, 2));
    const f = clamp(rem / Math.max(1e-9, c.wt + rem), 0.45, 0.92);
    const aLat = TH * f;
    const aLead = (TH - aLat) * 0.7; // 이어지는 가지는 조금만 꺾여 원가지가 들어온 방향(가로로 넓게)을 오래 지킨다
    const margin = (c.limb ? 12 : 8) * DEG;
    const minFork = margin + 2 * DEG;
    const room = (s: number) => (s < 0 ? h - lo : hi - h);
    let side = k % 2 === 0 ? side0 : -side0;
    if (room(side) < aLat * 0.6 && room(-side) > room(side)) side = -side;
    let ch = h + side * Math.min(aLat, Math.max(0, room(side)));
    let hn = clamp(clamp(h - side * aLead, -LIM_LEAD, LIM_LEAD) * 0.985, lo, hi);
    if ((ch - hn) * side < minFork) hn = clamp(ch - side * minFork, lo, hi);
    if ((ch - hn) * side < minFork) ch = clamp(hn + side * minFork, lo, hi);
    const clo = side < 0 ? lo : Math.min(hi, hn + margin);
    const chi = side < 0 ? Math.max(lo, hn - margin) : hi;
    out.push({ ch: clamp(ch, clo, chi), hn, wtAfter: rem, lo: clo, hi: chi });
    h = hn;
  }
  return out;
}

/** 원가지 X 의 곁가지마다 갈라지는 방향(카테고리 구조만으로). 자식 화면의 원가지 방향은 이 값을 ±ENTRY_LIMIT 안으로 다듬은 것 */
export function boughHeadings(scene: SceneInput): Map<number, number> {
  const items: PlanItem[] = scene.kids.map((k) => ({ uid: catUid(k.id), wt: Math.max(1, k.commits), limb: true }));
  if (scene.directCommits > 0) items.push({ uid: 0xd1ec7, wt: scene.directCommits, limb: false });
  const plan = planKids(items, scene.heading, -LIM_LAT, LIM_LAT, catUid(scene.id));
  return new Map(scene.kids.map((k, i) => [k.id, plan[i].ch]));
}

// ---- 가지 구조 ----

interface LeafSpec {
  kind: "leaf";
  doc: YggTreeDocument;
  categoryId: number;
  commits: Commit[];
  /** 마디 자리 수 */
  n: number;
  uid: number;
  wt: number;
}
interface LimbSpec {
  kind: "limb";
  role: "root" | "bough" | "chunk";
  categoryId: number;
  name: string;
  commits: number;
  kids: Spec[];
  uid: number;
  wt: number;
  docs: number;
}
interface OrbSpec {
  kind: "orb";
  categoryId: number;
  name: string;
  commits: number;
  grand: string[];
  showNames: boolean;
  uid: number;
  wt: number;
}
interface CapSpec {
  kind: "cap";
  owner: LimbSpec;
  uid: number;
  wt: number;
}
type Spec = LeafSpec | LimbSpec | OrbSpec | CapSpec;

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
  /** 겹침 검사에 쓰는 굵기: 그릴 때 더하는 굽이(bowOf)만큼 넓힌다 */
  cw: number;
  owner: LimbSpec | OrbSpec;
  /** 가지 안의 순서: -1 밑동, 0.. 갈림마다, 1e6 끝(구슬 줄기·이름표 줄기) */
  k: number;
}
/** 자리 막대: 구슬 둘레·이름표가 차지하는 곳(굵기 w 의 선분). 가지처럼 그리지는 않는다 */
interface Pad {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  w: number;
}
interface ShapeOrb {
  spec: OrbSpec;
  x: number;
  y: number;
  r: number;
}
interface Shape {
  tw: ShapeTwig[];
  lim: ShapeLim[];
  pad: Pad[];
  orbs: ShapeOrb[];
  labels: BranchLabel[];
  minis: Mini[];
}

const emptyShape = (): Shape => ({ tw: [], lim: [], pad: [], orbs: [], labels: [], minis: [] });

/** 작은 마디 간격의 배율: 이름표 배율을 따르되 1.6배까지(더 키우면 가지가 길어져 화면이 다시 줄어든다) */
const nodeUnit = (unit: number) => Math.min(unit, 1.6);

interface Ctx {
  small: boolean;
  gap: number;
  unit: number;
  measure: MeasureText;
}

function translate(sh: Shape, dx: number, dy: number) {
  for (const t of sh.tw)
    for (const p of t.pts) {
      p[0] += dx;
      p[1] += dy;
    }
  for (const l of [...sh.lim, ...sh.pad]) {
    l.x1 += dx;
    l.y1 += dy;
    l.x2 += dx;
    l.y2 += dy;
  }
  for (const o of sh.orbs) {
    o.x += dx;
    o.y += dy;
  }
  for (const a of sh.labels) {
    a.x += dx;
    a.y += dy;
  }
  for (const m of sh.minis)
    for (const p of [m.p, m.c, m.e]) {
      p.x += dx;
      p.y += dy;
    }
}

function merge(into: Shape, from: Shape) {
  into.tw.push(...from.tw);
  into.lim.push(...from.lim);
  into.pad.push(...from.pad);
  into.orbs.push(...from.orbs);
  into.labels.push(...from.labels);
  into.minis.push(...from.minis);
}

/** 자료 잔가지 선분(밑동 줄기는 붙는 축에 닿아 있으므로 뺀다) */
function flatT(sh: Shape): number[] {
  const out: number[] = [];
  for (const t of sh.tw) for (let i = 1; i < t.pts.length - 1; i++) out.push(t.pts[i][0], t.pts[i][1], t.pts[i + 1][0], t.pts[i + 1][1]);
  return out;
}
/** 가지 선분과 자리 막대(굵기 포함) */
function flatL(sh: Shape): number[] {
  const out: number[] = [];
  for (const l of sh.lim) out.push(l.x1, l.y1, l.x2, l.y2, l.cw);
  for (const l of sh.pad) out.push(l.x1, l.y1, l.x2, l.y2, l.w);
  return out;
}
function flatP(sh: Shape): number[] {
  const out: number[] = [];
  for (const l of sh.pad) out.push(l.x1, l.y1, l.x2, l.y2, l.w);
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
export function near(ax: number, ay: number, bx: number, by: number, cx: number, cy: number, dx: number, dy: number, thr: number): boolean {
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

function boxOf(list: number[], stride: number): [number, number, number, number] {
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (let i = 0; i < list.length; i += stride) {
    const pad = stride === 5 ? list[i + 4] / 2 : 0;
    x0 = Math.min(x0, list[i] - pad, list[i + 2] - pad);
    x1 = Math.max(x1, list[i] + pad, list[i + 2] + pad);
    y0 = Math.min(y0, list[i + 1] - pad, list[i + 3] - pad);
    y1 = Math.max(y1, list[i + 1] + pad, list[i + 3] + pad);
  }
  return [x0, y0, x1, y1];
}

/**
 * 옆 가지(c)와 위쪽(r)이 닿는지 보는 도구. 위쪽을 (dx,dy) 만큼 밀어 올린 상태에서 검사한다.
 * twigLead 면 옆 가지의 자료 잔가지가, 언제나 옆 가지의 자리 막대가 이어지는 줄기 (0,0)-(dx,dy) 와도 떨어져야 한다.
 */
function collider(cT: number[], cL: number[], cP: number[], rT: number[], rL: number[], leadW: number, twigLead: boolean, gap: number) {
  const PAD = Math.max(gap, 9) + 2; // 가장 큰 고정 여유(굵기 반은 상자·선분 쪽에서 따로 더한다)
  const cb = boxOf(cT, 4);
  const cb2 = boxOf(cL, 5);
  const cbox: [number, number, number, number] = [Math.min(cb[0], cb2[0]), Math.min(cb[1], cb2[1]), Math.max(cb[2], cb2[2]), Math.max(cb[3], cb2[3])];
  const rb1 = boxOf(rT, 4);
  const rb2 = boxOf(rL, 5);
  const rbox: [number, number, number, number] = [Math.min(rb1[0], rb2[0]), Math.min(rb1[1], rb2[1]), Math.max(rb1[2], rb2[2]), Math.max(rb1[3], rb2[3])];
  let hk = -1;
  let hi = 0;
  let hj = 0;
  const pair = (k: number, i: number, j: number, dx: number, dy: number): boolean => {
    if (k === 0) return near(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], rT[j] + dx, rT[j + 1] + dy, rT[j + 2] + dx, rT[j + 3] + dy, gap);
    if (k === 1) return near(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], rL[j] + dx, rL[j + 1] + dy, rL[j + 2] + dx, rL[j + 3] + dy, 8 + rL[j + 4] / 2);
    if (k === 2) return near(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], 0, 0, dx, dy, 5 + leadW / 2 + bowOf(Math.hypot(dx, dy)));
    if (k === 3) return near(cL[i], cL[i + 1], cL[i + 2], cL[i + 3], rT[j] + dx, rT[j + 1] + dy, rT[j + 2] + dx, rT[j + 3] + dy, 8 + cL[i + 4] / 2);
    if (k === 5) return near(cP[i], cP[i + 1], cP[i + 2], cP[i + 3], 0, 0, dx, dy, (cP[i + 4] + leadW) / 2 + 4 + bowOf(Math.hypot(dx, dy)));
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
    if (twigLead) for (let i = 0; i < cT.length; i += 4) if (pair(2, i, 0, dx, dy)) return hit(2, i, 0);
    for (let i = 0; i < cP.length; i += 5) if (pair(5, i, 0, dx, dy)) return hit(5, i, 0);
    if (cbox[0] - PAD > rbox[2] + dx || cbox[2] + PAD < rbox[0] + dx || cbox[1] - PAD > rbox[3] + dy || cbox[3] + PAD < rbox[1] + dy) return false;
    // 상대 쪽 둘레 상자에 닿을 수 있는 선분만 골라 짝을 맞춘다
    const out = (x0: number, y0: number, x1: number, y1: number, w: number, b: number[], ox: number, oy: number) =>
      Math.min(x0, x1) - w - PAD > b[2] + ox || Math.max(x0, x1) + w + PAD < b[0] + ox || Math.min(y0, y1) - w - PAD > b[3] + oy || Math.max(y0, y1) + w + PAD < b[1] + oy;
    const iT: number[] = [];
    const iL: number[] = [];
    const jT: number[] = [];
    const jL: number[] = [];
    for (let i = 0; i < cT.length; i += 4) if (!out(cT[i], cT[i + 1], cT[i + 2], cT[i + 3], 0, rbox, dx, dy)) iT.push(i);
    for (let i = 0; i < cL.length; i += 5) if (!out(cL[i], cL[i + 1], cL[i + 2], cL[i + 3], cL[i + 4] / 2, rbox, dx, dy)) iL.push(i);
    for (let j = 0; j < rT.length; j += 4) if (!out(rT[j] + dx, rT[j + 1] + dy, rT[j + 2] + dx, rT[j + 3] + dy, 0, cbox, 0, 0)) jT.push(j);
    for (let j = 0; j < rL.length; j += 5) if (!out(rL[j] + dx, rL[j + 1] + dy, rL[j + 2] + dx, rL[j + 3] + dy, rL[j + 4] / 2, cbox, 0, 0)) jL.push(j);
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

function buildTwig(leaf: LeafSpec, h: number, lo: number, hi: number, cx: Ctx): Shape {
  // 작은 마디는 이름표 배율(unit)만큼 함께 키운다: 크게 줄여 보는 가지에서도 마디가 한 알씩 보이게
  const u = cx.small ? nodeUnit(cx.unit) : 1;
  const stem = cx.small ? 10 * u : 26;
  const total = cx.small ? (SMALL_START + (leaf.n - 1) * SMALL_STEP + 5) * u : NODE_START + (leaf.n - 1) * NODE_STEP + 6;
  const pts: number[][] = [[0, 0]];
  let x = ux(h) * stem;
  let y = uy(h) * stem;
  let s = stem;
  let hh = h;
  pts.push([x, y]);
  const step = cx.small ? 40 : TWIG_STEP;
  while (s < total - 0.01) {
    const d = Math.min(step, total - s);
    hh = clamp(clamp(hh * BEND, Math.min(lo, hh), Math.max(hi, hh)), lo, hi);
    x += ux(hh) * d;
    y += uy(hh) * d;
    s += d;
    pts.push([x, y]);
  }
  return { ...emptyShape(), tw: [{ leaf, pts }] };
}

/** 글자 폭으로 알약 크기 */
function pill(cx: Ctx, categoryId: number, kind: BranchLabel["kind"], name: string, count: string, font: number): BranchLabel {
  const u = cx.unit;
  const text = name.length > 16 ? `${name.slice(0, 15)}…` : name;
  const nameW = cx.measure(text, font) * u;
  const cw = count ? cx.measure(count, 11) * u + 6 * u : 0;
  const h = (kind === "mini" ? 17 : 21) * u;
  return { categoryId, kind, text, count, nameW, font: font * u, x: 0, y: 0, w: nameW + cw + 16 * u, h };
}

/** 이름표 네모를 덮는 자리 막대: 둥근 끝이 네모의 모서리까지 덮도록 굵기를 h·√2 로 */
const padOf = (a: BranchLabel): Pad => ({ x1: a.x + a.h / 2, y1: a.y + a.h / 2, x2: a.x + a.w - a.h / 2, y2: a.y + a.h / 2, w: a.h * Math.SQRT2 + 2 });
const boxHit = (a: BranchLabel, b: BranchLabel, m: number) => a.x < b.x + b.w + m && b.x < a.x + a.w + m && a.y < b.y + b.h + m && b.y < a.y + a.h + m;

/** 아래가 더 있는 곁가지: 살짝 휘는 줄기 + 끝에 구슬, 구슬 둘레 작은 가지, 구슬 아래 바깥쪽에 이름표 */
function buildOrb(o: OrbSpec, h: number, lo: number, hi: number, cx: Ctx, baseW: number): Shape {
  const sh = emptyShape();
  const L = (70 + 34 * Math.log10(1 + o.commits)) * (o.showNames ? 1.25 : 1);
  const w0 = baseW;
  const w1 = Math.max(1.6, 0.22 * w0);
  let x = 0;
  let y = 0;
  let hh = h;
  const N = 6; // 굵기가 한 구간에서 반 이하로 떨어지지 않게 잘게
  for (let i = 0; i < N; i++) {
    const nx = x + ux(hh) * (L / N);
    const ny = y + uy(hh) * (L / N);
    const w = w0 + (w1 - w0) * ((i + 1) / N);
    sh.lim.push({ x1: x, y1: y, x2: nx, y2: ny, w, cw: w, owner: o, k: i });
    x = nx;
    y = ny;
    hh = clamp(hh * 0.965, lo, hi);
  }
  // 곁가지가 적으면(4개 이하, 이름 붙은 작은 가지) 구슬·작은 가지를 더 크게: 성긴 화면이 허전하지 않게
  const r = clamp(3.2 + 2.4 * Math.log10(1 + o.commits), 5, 12) * (o.showNames ? 1.5 : 1);
  sh.orbs.push({ spec: o, x, y, r });
  const u = cx.unit;
  // 작은 가지: 구슬 위로 부채꼴(150°), 처지지 않게 ±MAX_HEADING 안
  const m = Math.min(9, o.grand.length);
  const long = o.showNames ? 62 : 26;
  let reach = r * 2.6;
  const placed: BranchLabel[] = [];
  for (let i = 0; i < m; i++) {
    const al = clamp(hh * 0.5 + ((i + 0.5) / m - 0.5) * 150 * DEG + (hash01(o.uid + i, 3) - 0.5) * 10 * DEG, -LIM_LAT, LIM_LAT);
    const len = long + 10 * hash01(o.uid + i, 4);
    const e = { x: x + ux(al) * len, y: y + uy(al) * len - len * 0.1 };
    sh.minis.push({ p: { x, y }, c: { x: x + ux(al) * len * 0.55, y: y + uy(al) * len * 0.55 }, e });
    reach = Math.max(reach, len + 6);
    if (o.showNames) {
      const a = pill(cx, o.categoryId, "mini", o.grand[i], "", 11);
      const s = ux(al);
      a.x = s < -0.3 ? e.x - 5 * u - a.w : s > 0.3 ? e.x + 5 * u : e.x - a.w / 2;
      a.y = s < -0.3 || s > 0.3 ? e.y - a.h / 2 - 3 * u : e.y - a.h - 5 * u;
      // 자리가 없으면 작은 가지 끝 위쪽 가운데도 본다(작은 가지마다 이름을 다 붙이려고)
      if (placed.some((b) => boxHit(a, b, 3))) {
        a.x = e.x - a.w / 2;
        a.y = e.y - a.h - 5 * u;
      }
      if (!placed.some((b) => boxHit(a, b, 3))) placed.push(a);
    }
  }
  sh.pad.push({ x1: x, y1: y, x2: x, y2: y + 0.01, w: reach * 2 });
  // 이름표: 구슬 아래, 줄기가 오는 반대쪽(바깥쪽)
  const side = Math.sign(hh) || Math.sign(h) || 1;
  const a = pill(cx, o.categoryId, "orb", o.name, fmt(o.commits), 12);
  a.x = side < 0 ? x - 8 * u - a.w : x + 8 * u;
  a.y = y + r + 6 * u;
  sh.labels.push(a, ...placed);
  for (const b of [a, ...placed]) sh.pad.push(padOf(b));
  return sh;
}

/** 마지막 단계 곁가지의 끝: 짧은 끝줄기와 이름표 */
function buildCap(c: CapSpec, h: number, cx: Ctx, baseW: number): Shape {
  const sh = emptyShape();
  const len = 22;
  const tx = ux(h) * len;
  const ty = uy(h) * len;
  const cw = Math.max(1, 0.5 * baseW);
  sh.lim.push({ x1: 0, y1: 0, x2: tx, y2: ty, w: cw, cw, owner: c.owner, k: 1e6 });
  const a = pill(cx, c.owner.categoryId, "leaf", c.owner.name, fmt(c.owner.commits), 12);
  const u = cx.unit;
  const s = ux(h);
  a.x = s < -0.35 ? tx - 4 * u - a.w : s > 0.35 ? tx + 4 * u : tx - a.w / 2;
  a.y = s < -0.35 || s > 0.35 ? ty - a.h - 2 * u : ty - a.h - 6 * u;
  sh.labels.push(a);
  sh.pad.push(padOf(a));
  return sh;
}

/** baseW: 이 가지 밑동의 굵기(부모 가지가 정한다) */
function build(spec: Spec, h: number, lo: number, hi: number, cx: Ctx, baseW: number): Shape {
  if (spec.kind === "leaf") return buildTwig(spec, h, lo, hi, cx);
  if (spec.kind === "orb") return buildOrb(spec, h, lo, hi, cx, baseW);
  if (spec.kind === "cap") return buildCap(spec, h, cx, baseW);
  return buildLimb(spec, h, lo, hi, cx, baseW);
}

/** 곁가지·묶음은 갈라지는 자리의 원가지 굵기의 이만큼에서 시작한다 */
const KID_GIRTH = 0.47;

function limbLineWidth(node: LimbSpec, wt: number): number {
  return node.role === "chunk" ? chunkWidth(wt) : boughWidth(wt);
}

function buildLimb(node: LimbSpec, h0: number, lo: number, hi: number, cx: Ctx, baseW: number): Shape {
  const kids = node.kids;
  // 굵기: 밑동 baseW 에서 남은 무게만큼 가늘어진다(꼴은 limbLineWidth, 크기는 baseW 에 맞춘다)
  const sc = baseW / limbLineWidth(node, node.wt);
  const widthAt = (wt: number) => limbLineWidth(node, wt) * sc;
  const plan = planKids(
    kids.map((c) => ({ uid: c.uid, wt: c.wt, limb: c.kind !== "leaf", wild: c.kind === "limb" && c.role === "chunk" })),
    h0,
    lo,
    hi,
    node.uid,
  );
  // 마지막 단계에 자료가 적으면(12개 이하) 잔가지를 원가지를 따라 고르게: 원가지 길이를 가장 긴 잔가지에 맞추고
  // 밑동 30% 지점부터 끝까지 같은 간격으로 단다(긴 맨가지 끝에 잔가지가 몰려 빗자루가 되지 않게)
  const twigLen = (c: Spec): number => (c.kind === "leaf" ? NODE_START + (c.n - 1) * NODE_STEP : c.kind === "limb" ? Math.max(0, ...c.kids.map(twigLen)) : 0);
  const even = node.role === "root" && !cx.small && node.docs <= 12 && kids.length > 1 ? (0.7 * 0.9 * Math.max(...kids.map(twigLen))) / (kids.length - 1) : 0;
  let forks = 0;
  let rest: Shape | null = null;
  for (let k = kids.length - 1; k >= 0; k--) {
    const p = plan[k];
    const c = kids[k];
    // 마지막 자식은 가지 끝을 잇는다(원가지의 연장): 그 자리의 굵기 그대로 시작한다. 옆으로 갈라지는 자식만 KID_GIRTH
    const child = build(c, p.ch, p.lo, p.hi, cx, k === kids.length - 1 ? widthAt(c.wt) : KID_GIRTH * widthAt(p.wtAfter + c.wt));
    if (rest === null) {
      rest = child;
      continue;
    }
    const vx = ux(p.hn);
    const vy = uy(p.hn);
    const w = widthAt(p.wtAfter);
    // 원가지에 긴 자료 잔가지가 바로 달리면(마지막 단계) 갈림 사이를 잔가지 길이에 맞춰 벌린다: 한 곳에서 빗자루처럼 뻗지 않게
    const longTwig = node.role === "root" && c.kind === "leaf" && !cx.small ? Math.min(150, 0.2 * (NODE_START + (c.n - 1) * NODE_STEP)) : 0;
    const start = Math.max(longTwig, even, node.role === "root" ? MIN_FORK_TRUNK : c.kind === "leaf" ? MIN_FORK_TWIG : MIN_FORK_LIMB);
    const childT = flatT(child);
    const childL = flatL(child);
    const restT = flatT(rest);
    const restL = flatL(rest);
    // 먼저 옆 가지의 구슬 둘레·이름표가 이어지는 줄기와도 떨어지는 자리를 찾는다. 구슬이 줄기에 가까이 붙어(짧은 구슬 줄기)
    // 밀어도 떨어질 수 없으면, 그 검사만 빼고 다시 찾는다(이름표끼리·가지·마디와는 언제나 떨어진다)
    let ell = start;
    const strict = collider(childT, childL, flatP(child), restT, restL, w, c.kind === "limb", cx.gap);
    for (; ell < PUSH_SOFT; ell += PUSH_STEP) if (!strict(ell * vx, ell * vy)) break;
    if (ell >= PUSH_SOFT) {
      const loose = collider(childT, childL, [], restT, restL, w, c.kind === "limb", cx.gap);
      for (ell = start; ell < PUSH_SOFT; ell += PUSH_STEP) if (!loose(ell * vx, ell * vy)) break;
    }
    if (ell >= PUSH_SOFT) {
      // 옆 가지의 잔가지가 이어지는 줄기의 연장선 위에 있으면 밀어도 소용없다: 위쪽과만 떨어지는 자리
      const rest0 = collider(childT, childL, [], restT, restL, w, false, cx.gap);
      for (ell = start; ell < PUSH_MAX; ell += PUSH_STEP) if (!rest0(ell * vx, ell * vy)) break;
    }
    forks += ell;
    translate(rest, ell * vx, ell * vy);
    rest.lim.push({ x1: 0, y1: 0, x2: ell * vx, y2: ell * vy, w, cw: node.role === "chunk" ? w : segCw(w, 0, 0, ell * vx, ell * vy), owner: node, k });
    merge(rest, child);
  }
  const shape = rest ?? emptyShape();
  const base = node.role === "root" ? (even > 0 ? Math.max(TRUNK_BASE, (0.3 / 0.7) * forks) : TRUNK_BASE) : node.role === "bough" ? 34 + 6 * Math.sqrt(node.docs) : (16 + 4 * Math.sqrt(node.docs)) * (0.6 + 0.9 * hash01(node.uid, 31));
  const bx = ux(h0) * base;
  const by = uy(h0) * base;
  translate(shape, bx, by);
  shape.lim.push({ x1: 0, y1: 0, x2: bx, y2: by, w: baseW, cw: node.role === "chunk" ? baseW : segCw(baseW, 0, 0, bx, by), owner: node, k: -1 });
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

/**
 * 꺾은선에 완만한 굽이를 준다: 구간마다 가운데가 옆으로 bowOf(길이)만큼 불룩한 호(좌우 번갈아). 꼭짓점(갈림 자리)은 그대로다.
 * from 앞의 구간은 곧게 둔다(곁가지가 갈라지는 방향 그대로 나가게). 겹침 검사는 이 굽이만큼 넓힌 굵기로 했다(segCw).
 */
function bowed(c: { path: Pt[]; widths: number[] }, seed: number, from = 0): { path: Pt[]; widths: number[] } {
  const path: Pt[] = [c.path[0]];
  const widths: number[] = [c.widths[0]];
  const N = 8;
  for (let i = 0; i + 1 < c.path.length; i++) {
    const a = c.path[i];
    const b = c.path[i + 1];
    const w0 = c.widths[i];
    const w1 = c.widths[i + 1];
    const len = Math.hypot(b.x - a.x, b.y - a.y);
    if (i < from || len < 1) {
      path.push(b);
      widths.push(w1);
      continue;
    }
    const amp = bowOf(len) * ((i + seed) % 2 ? 1 : -1);
    const nx = -(b.y - a.y) / len;
    const ny = (b.x - a.x) / len;
    for (let j = 1; j <= N; j++) {
      const t = j / N;
      const o = amp * Math.sin(Math.PI * t);
      path.push({ x: a.x + (b.x - a.x) * t + nx * o, y: a.y + (b.y - a.y) * t + ny * o });
      widths.push(w0 + (w1 - w0) * t);
    }
  }
  return { path, widths };
}

/** 가지 끝을 잇는 자료 잔가지의 굵기에 맞춘 가는 끝 */
const TWIG_TIP_W = 1.5;

/**
 * 꺾은선의 굵기를 밑동 w0 에서 끝 tip 까지 길이를 따라 끊김 없이(곧게) 줄인다. 긴 구간은 잘게 나눠
 * 이어지는 구간 사이 굵기가 반 이하로 떨어지지 않게 한다. 겹침 검사에 쓴 굵기보다 굵어지지 않는다.
 */
function tapered(c: { path: Pt[]; widths: number[] }, w0: number, tip: number): { path: Pt[]; widths: number[] } {
  let L = 0;
  for (let i = 1; i < c.path.length; i++) L += Math.hypot(c.path[i].x - c.path[i - 1].x, c.path[i].y - c.path[i - 1].y);
  if (L <= 0) return c;
  const step = L / 24;
  const path: Pt[] = [c.path[0]];
  const old: number[] = [c.widths[0]];
  const at: number[] = [0];
  let s = 0;
  for (let i = 1; i < c.path.length; i++) {
    const a = c.path[i - 1];
    const b = c.path[i];
    const len = Math.hypot(b.x - a.x, b.y - a.y);
    const m = Math.max(1, Math.ceil(len / step - 1e-9));
    for (let j = 1; j <= m; j++) {
      const t = j / m;
      path.push(j === m ? b : { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
      old.push(c.widths[i - 1] + (c.widths[i] - c.widths[i - 1]) * t);
      at.push(s + len * t);
    }
    s += len;
  }
  return { path, widths: at.map((x, i) => Math.min(old[i], tip + (w0 - tip) * (1 - x / L))) };
}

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

/** 잔가지들: 자료가 CHUNK_OVER 개를 넘으면 자료 번호 순으로 CHUNK_SIZE 개 안팎씩 이름 없는 묶음으로 */
function chunked(leaves: LeafSpec[], categoryId: number): Spec[] {
  if (leaves.length <= CHUNK_OVER) return leaves;
  const parts = Math.ceil(leaves.length / CHUNK_SIZE);
  const out: LimbSpec[] = [];
  for (let p = 0; p < parts; p++) {
    const part = leaves.slice(Math.floor((p * leaves.length) / parts), Math.floor(((p + 1) * leaves.length) / parts));
    out.push({ kind: "limb", role: "chunk", categoryId, name: "", commits: 0, kids: part, uid: (part[0].uid * 7 + 3) >>> 0, wt: part.reduce((s, k) => s + k.wt, 0), docs: part.length });
  }
  return out;
}

function leafOf(doc: YggTreeDocument, categoryId: number, small: boolean): LeafSpec {
  const all = doc.commits;
  const commits = small ? all.slice(-SMALL_MAX) : all;
  // 보여 주는 변경 수로만 길이를 정한다(서버는 자료마다 최근 것만 준다: 가장 큰 seq 로 정하면 앞에 숨은 변경만큼 길어진다)
  const n = Math.max(1, commits.length);
  return { kind: "leaf", doc, categoryId, commits, n, uid: doc.document.id * 31 + 7, wt: Math.max(1, doc.total_commits) };
}

export interface LayoutOptions {
  measure?: MeasureText;
  /** 이름표 크기 배율(1 = 계산 좌표 12px) */
  unit?: number;
  /** 원가지 밑동 굵기(계산 좌표). 없으면 변경 수로 정한 굵기(boughWidth) */
  girth?: number;
}

/**
 * 가지 화면 하나의 모든 자리. scene 은 카테고리 구조(branchScene), tree 는 그려질 자료(X 와 마지막 단계 곁가지에 바로 든 자료).
 * 아래 카테고리가 없으면(scene.kids 가 비면) 마지막 단계 화면(큰 마디)이다.
 */
export function layoutBranch(scene: SceneInput, tree: YggTree | null, opts: LayoutOptions = {}): BranchLayout {
  const final = scene.kids.length === 0;
  const unit = opts.unit ?? 1;
  const cx: Ctx = { small: !final, gap: final ? 18 : 14 * nodeUnit(unit), unit, measure: opts.measure ?? estimateText };
  const docsOf = (id: number) =>
    (tree?.branches.find((b) => b.category.id === id)?.documents ?? [])
      .slice()
      .sort((a, b) => a.document.id - b.document.id)
      .slice(0, final ? BIG_DOCS : SMALL_DOCS);

  const boughSpecs: Spec[] = scene.kids.map((k) => {
    if (k.grand.length > 0) return { kind: "orb", categoryId: k.id, name: k.name, commits: k.commits, grand: k.grand, showNames: scene.kids.length <= 4, uid: catUid(k.id), wt: Math.max(1, k.commits) } satisfies OrbSpec;
    const leaves = docsOf(k.id).map((d) => leafOf(d, k.id, true));
    const limb: LimbSpec = { kind: "limb", role: "bough", categoryId: k.id, name: k.name, commits: k.commits, kids: [], uid: catUid(k.id), wt: Math.max(1, k.commits), docs: leaves.length };
    limb.kids = [...chunked(leaves, k.id), { kind: "cap", owner: limb, uid: catUid(k.id) + 1, wt: Math.max(1, k.commits * 0.25) }];
    return limb;
  });
  const direct = docsOf(scene.id).map((d) => leafOf(d, scene.id, !final));
  // X 에 바로 든 자료의 무게: 카테고리 구조의 변경 수(곁가지 방향이 자료에 기대지 않게)를 보이는 자료에 나눠 준다
  const shownWt = direct.reduce((s, l) => s + l.wt, 0);
  for (const l of direct) l.wt = scene.directCommits > 0 && shownWt > 0 ? (scene.directCommits * l.wt) / shownWt : l.wt;
  const rootKids = [...boughSpecs, ...chunked(direct, scene.id)];
  const root: LimbSpec = { kind: "limb", role: "root", categoryId: scene.id, name: "", commits: 0, kids: rootKids, uid: catUid(scene.id), wt: rootKids.reduce((s, k) => s + k.wt, 0), docs: direct.length };
  const girth = opts.girth ?? boughWidth(root.wt);
  const shape = rootKids.length ? buildLimb(root, scene.heading, -LIM_LAT, LIM_LAT, cx, girth) : { ...emptyShape(), lim: [{ x1: 0, y1: 0, x2: ux(scene.heading) * TRUNK_BASE, y2: uy(scene.heading) * TRUNK_BASE, w: girth, cw: girth, owner: root, k: -1 }] };

  const byOwner = new Map<LimbSpec | OrbSpec, ShapeLim[]>();
  for (const l of shape.lim) {
    const list = byOwner.get(l.owner) ?? [];
    list.push(l);
    byOwner.set(l.owner, list);
  }
  const trunkChain = bowed(chainOf(byOwner.get(root)!), scene.id);

  const headings = boughHeadings(scene);
  const boughs: LaidBough[] = [];
  const limbs: LaidLimb[] = [];
  for (const [owner, segs] of byOwner) {
    if (owner === root) continue;
    const chain = owner.kind === "limb" && owner.role === "bough" ? bowed(chainOf(segs), owner.categoryId, 1) : chainOf(segs);
    // 곁가지(끝 이름표 줄기까지)와 잔가지 묶음(끝을 잇는 잔가지까지)도 끝으로 가며 끊김 없이 가늘게
    const { path, widths } = owner.kind === "orb" ? chain : tapered(chain, chain.widths[0], owner.role === "bough" ? 0.9 : TWIG_TIP_W);
    if (owner.kind === "orb") {
      const o = shape.orbs.find((x) => x.spec === owner)!;
      boughs.push({ categoryId: owner.categoryId, name: owner.name, commits: owner.commits, kind: "orb", path, widths, heading: headings.get(owner.categoryId) ?? 0, orb: { x: o.x, y: o.y, r: o.r }, focus: { x: o.x, y: o.y } });
    } else if (owner.role === "bough") {
      const mid = path[Math.floor(path.length / 2)];
      boughs.push({ categoryId: owner.categoryId, name: owner.name, commits: owner.commits, kind: "leaf", path, widths, heading: headings.get(owner.categoryId) ?? 0, orb: null, focus: mid });
    } else limbs.push({ categoryId: owner.categoryId, path, widths });
  }
  // 원가지: 밑동 girth 에서 끝까지 끊김 없이 가늘어진다. 끝은 그 끝을 잇는 가지(곁가지·묶음)의 시작 굵기, 잔가지면 가는 끝
  const end = trunkChain.path[trunkChain.path.length - 1];
  const next = [...boughs, ...limbs].find((b) => Math.hypot(b.path[0].x - end.x, b.path[0].y - end.y) < 1e-6);
  const trunkTaper = tapered(trunkChain, trunkChain.widths[0], Math.min(trunkChain.widths[0], next ? next.widths[0] : TWIG_TIP_W));
  trunkChain.path = trunkTaper.path;
  trunkChain.widths = trunkTaper.widths;
  // 화면 아래 구석 밖에서 들어오는 부분: 들어오는 방향의 반대쪽으로 길게, 아래로 갈수록 넓게(맨 아래 1.9배)
  const back = [TRUNK_BELOW, 360, 170, 70];
  const flare = back.map((d) => ({ x: -ux(scene.heading) * d, y: -uy(scene.heading) * d }));
  const flareW = back.map((d) => trunkChain.widths[0] * (1 + 0.9 * Math.pow(d / TRUNK_BELOW, 0.8)));
  const trunk = [...flare, ...trunkChain.path];
  const trunkWidths = [flareW[0], ...flareW.slice(1), trunkChain.widths[0], ...trunkChain.widths.slice(1)];

  boughs.sort((a, b) => a.categoryId - b.categoryId);
  limbs.sort((a, b) => a.categoryId - b.categoryId || a.path[0].x - b.path[0].x || a.path[0].y - b.path[0].y);

  const laid: LaidBranch[] = shape.tw.map(({ leaf, pts }) => {
    const path = pts.map(([x, y]) => ({ x, y }));
    let length = 0;
    for (let i = 1; i < path.length; i++) length += Math.hypot(path[i].x - path[i - 1].x, path[i].y - path[i - 1].y);
    const nodes: LaidNode[] = leaf.commits.map((commit, i) => {
      const s = cx.small ? (SMALL_START + i * SMALL_STEP) * nodeUnit(unit) : NODE_START + i * NODE_STEP;
      const p = along(path, s);
      return { commit, x: p.x, y: p.y, s };
    });
    const id = leaf.doc.document.id;
    const faded = cx.small ? leaf.doc.total_commits > leaf.commits.length : (leaf.commits[0]?.seq ?? 1) > 1;
    return { documentId: id, title: leaf.doc.document.title, categoryId: leaf.categoryId, path, length, nodes, phase: hash01(id, 5), faded, small: cx.small };
  });
  laid.sort((a, b) => a.documentId - b.documentId);

  // 장식 잔가지와 빛점: 원가지·곁가지를 따라 가늘고 흐리게. 자료 잔가지·이름표·구슬 둘레와 닿지 않는 것만
  const deco: Deco[] = [];
  const dots: Dot[] = [];
  const twigSegs = flatT(shape).concat(shape.tw.flatMap((t) => [t.pts[0][0], t.pts[0][1], t.pts[1][0], t.pts[1][1]]));
  const pads = flatP(shape);
  const free = (a: Pt, b: Pt) => {
    for (let i = 0; i < twigSegs.length; i += 4) if (near(a.x, a.y, b.x, b.y, twigSegs[i], twigSegs[i + 1], twigSegs[i + 2], twigSegs[i + 3], 7)) return false;
    for (let i = 0; i < pads.length; i += 5) if (near(a.x, a.y, b.x, b.y, pads[i], pads[i + 1], pads[i + 2], pads[i + 3], pads[i + 4] / 2 + 3)) return false;
    return true;
  };
  // 첫 화면 수관만큼 풍성하게: 가지 굵기에 맞춘 크기로 촘촘히, 잔가지에서 한 번 더 갈라진 잔가지와 빛점
  const ds = Math.max(1, girth / 12);
  const sprout = (path: Pt[], seed: number, every: number, size: number) => {
    let total = 0;
    for (let i = 1; i < path.length; i++) total += Math.hypot(path[i].x - path[i - 1].x, path[i].y - path[i - 1].y);
    const n = Math.round(total / every);
    for (let i = 0; i < n; i++) {
      const s = total * (0.12 + 0.85 * ((i + hash01(seed + i, 11)) / Math.max(1, n)));
      const p = along(path, s);
      const q = along(path, Math.min(total, s + 4));
      const h = Math.atan2(q.x - p.x, p.y - q.y);
      const al = clamp(h + (i % 2 ? 1 : -1) * (30 + 30 * hash01(seed + i, 12)) * DEG, -LIM_LAT, LIM_LAT);
      const len = size * (0.6 + 0.4 * hash01(seed + i, 13));
      const e = { x: p.x + ux(al) * len, y: p.y + uy(al) * len - len * 0.12 };
      const start = { x: p.x + ux(al) * 4, y: p.y + uy(al) * 4 };
      if (!free(start, e)) continue;
      const big = size > 26 * ds;
      deco.push({ p, c: { x: p.x + ux(al) * len * 0.5, y: p.y + uy(al) * len * 0.5 }, e, w: (big ? 1.1 : 0.8) * Math.sqrt(ds), a: big ? 0.45 : 0.36 });
      dots.push({ x: e.x, y: e.y, r: (0.7 + 0.8 * hash01(seed + i, 14)) * Math.sqrt(ds), a: 0.45 + 0.5 * hash01(seed + i, 15) });
      // 한 번 더 갈라진 잔가지(가운데쯤에서 바깥으로)
      const m = { x: p.x + ux(al) * len * 0.55, y: p.y + uy(al) * len * 0.55 - len * 0.05 };
      const al2 = clamp(al + (i % 2 ? 1 : -1) * (28 + 20 * hash01(seed + i, 20)) * DEG, -LIM_LAT, LIM_LAT);
      const len2 = len * (0.45 + 0.2 * hash01(seed + i, 21));
      const e2 = { x: m.x + ux(al2) * len2, y: m.y + uy(al2) * len2 - len2 * 0.1 };
      if (free(m, e2)) {
        deco.push({ p: m, c: { x: m.x + ux(al2) * len2 * 0.5, y: m.y + uy(al2) * len2 * 0.5 }, e: e2, w: 0.7 * Math.sqrt(ds), a: 0.32 });
        dots.push({ x: e2.x, y: e2.y, r: (0.5 + 0.7 * hash01(seed + i, 22)) * Math.sqrt(ds), a: 0.35 + 0.5 * hash01(seed + i, 23) });
      }
      for (let j = 0; j < 2; j++) {
        const t = hash01(seed + i * 7 + j, 24) * Math.PI * 2;
        const rr = (6 + 14 * hash01(seed + i * 7 + j, 25)) * ds;
        dots.push({ x: e.x + Math.cos(t) * rr, y: e.y + Math.sin(t) * rr * 0.8, r: (0.4 + 0.6 * hash01(seed + i * 7 + j, 26)) * Math.sqrt(ds), a: 0.25 + 0.4 * hash01(seed + i * 7 + j, 27) });
      }
    }
  };
  sprout(trunkChain.path, catUid(scene.id), (final ? 40 : 22) * ds, 38 * ds);
  for (const b of boughs) sprout(b.path, catUid(b.categoryId), 16 * ds, 24 * ds);
  for (const o of shape.orbs)
    for (let i = 0; i < 12; i++) {
      const a = hash01(o.spec.uid + i, 16) * Math.PI * 2;
      const rr = o.r * 1.6 + Math.sqrt(hash01(o.spec.uid + i, 17)) * 26;
      dots.push({ x: o.x + Math.cos(a) * rr, y: o.y + Math.sin(a) * rr * 0.8 - 6, r: 0.5 + 0.8 * hash01(o.spec.uid + i, 18), a: 0.3 + 0.5 * hash01(o.spec.uid + i, 19) });
    }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  const grow = (x: number, y: number) => {
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (y < minY) minY = y;
    if (y > maxY) maxY = y;
  };
  grow(0, 0);
  trunkChain.path.forEach((p) => grow(p.x, p.y));
  boughs.forEach((b) => b.path.forEach((p) => grow(p.x, p.y)));
  limbs.forEach((b) => b.path.forEach((p) => grow(p.x, p.y)));
  laid.forEach((b) => b.path.forEach((p) => grow(p.x, p.y)));
  shape.minis.forEach((m) => grow(m.e.x, m.e.y));
  shape.orbs.forEach((o) => {
    grow(o.x - o.r * 2, o.y - o.r * 2);
    grow(o.x + o.r * 2, o.y + o.r * 2);
  });
  shape.labels.forEach((a) => {
    grow(a.x, a.y);
    grow(a.x + a.w, a.y + a.h);
  });
  // 작은 가지 이름(덤)은 가지·잔가지 위에 얹히면 뺀다(구슬이 원가지에 붙어 자리 막대 검사를 늦춘 경우)
  const lines = [trunkChain.path, ...boughs.map((b) => b.path), ...limbs.map((b) => b.path), ...laid.map((b) => b.path)];
  const onLine = (a: BranchLabel) => {
    const cxl = a.x + a.w / 2;
    const cyl = a.y + a.h / 2;
    for (const p of lines)
      for (let i = 1; i < p.length; i++) if (near(p[i - 1].x, p[i - 1].y, p[i].x, p[i].y, cxl - a.w / 2 + a.h / 2, cyl, cxl + a.w / 2 - a.h / 2, cyl, a.h / 2 + 2)) return true;
    return false;
  };
  const labels = shape.labels.filter((a) => a.kind !== "mini" || !onLine(a)).sort((a, b) => a.categoryId - b.categoryId || a.kind.localeCompare(b.kind) || a.x - b.x);
  return {
    final,
    heading: scene.heading,
    trunk,
    trunkWidths,
    boughs,
    limbs,
    branches: laid,
    labels,
    minis: shape.minis,
    deco,
    dots,
    nodeCount: laid.reduce((m, b) => m + b.nodes.length, 0),
    bounds: { minX, minY, maxX, maxY },
    unit: cx.unit,
  };
}
