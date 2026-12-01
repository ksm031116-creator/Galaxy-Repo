// 나무 배치(순수 계산). 같은 입력이면 언제나 같은 그림이 나오고, 화면·시간·무작위에 기대지 않는다.
//
// 배치 규칙: "자료마다 자기 각도 칸을 받는 부채꼴"(방사형 덴드로그램, D3 radial tree/cluster 와 같은 생각).
//  - 부채꼴: 줄기 꼭대기(CROWN)를 중심으로 위쪽 ±85°(FAN_HALF). 어떤 가지도 수평보다 아래로 눕지 않는다.
//  - 칸 나누기: 부채꼴을 큰 가지(카테고리 번호 순) 구역으로 나누되 자료 수에 비례하게(큰 가지마다 최소 몫이 있다),
//    구역 사이에는 칸 1.5개 폭의 틈을 둔다. 구역 안에서 자료마다 같은 폭의 각도 칸을 자료 번호 순으로 받는다.
//    그래서 자료가 새로 생기면 칸이 다시 나뉘어 기존 가지가 조금 움직인다. 순서(자료 번호)와 큰 가지는 그대로다.
//  - 고리 반지름 ring: 이웃한 두 칸의 가운데가 ring 에서 SLOT_GAP 이상 떨어지게 정한다(최소 MIN_RING). 자료가 많을수록 나무가 커진다.
//  - 자료 가지 = (가) 큰 가지 위의 붙는 자리 P 에서 칸의 고리 위 자리 S 까지의 곡선 + (나) S 부터 CROWN 에서 바깥으로 뻗는 곧은 방사선.
//    곡선은 CROWN 기준 극좌표에서 반지름은 고르게, 각도는 부드러운 계단(smoothstep)으로 바뀐다: 큰 가지와 방사선이 모두 CROWN 에서
//    뻗는 직선이라 양 끝에서 그 방향으로 닿는다. 붙는 자리는 깃털 순서(가운데에서 먼 칸일수록 줄기 쪽)라 같은 쪽의 곡선끼리 엇갈리지 않는다.
//  - 마디는 (나) 위에만 놓인다: 마디 k(그 자료 안의 순서 seq)는 S 에서 NODE_START + (seq-1)*NODE_STEP 바깥. 방사선끼리는 바깥으로
//    갈수록 멀어지므로 마디가 겹치지 않는다. 변경이 생기면 가지 끝에 마디가 하나 더 붙을 뿐 앞의 마디는 그대로다.
import type { Commit, YggTree, YggTreeDocument } from "../../shared/api/types";

export interface Pt {
  x: number;
  y: number;
}

export const NODE_START = 34;
export const NODE_STEP = 15;
export const TRUNK_HEIGHT = 170;
/** 부채꼴 반폭(위에서 잰 각도, 라디안). 85°: 가장 바깥 자료 가지도 수평보다 위를 향한다 */
export const FAN_HALF = (85 * Math.PI) / 180;
/** 고리 반지름의 최솟값(자료가 적을 때의 나무 크기) */
export const MIN_RING = 230;
/** 이웃한 두 자료 칸의 가운데가 고리에서 떨어지는 최소 거리(px). 마디는 고리보다 바깥이라 이보다 더 떨어진다 */
export const SLOT_GAP = 16;
/** 큰 가지 구역 사이의 틈(칸 몇 개 폭) */
const ZONE_GAP = 1.5;
/** 큰 가지마다 받는 최소 몫(칸 수): max(2, 전체 자료의 4%) */
const MIN_SHARE = 2;
const MIN_SHARE_RATIO = 0.04;
/** 큰 가지 길이 = ring 의 90% */
const BOUGH_REACH = 0.9;
/** 자료 가지가 큰 가지에 붙는 자리(큰 가지 길이의 비율) */
const ATTACH_FROM = 0.3;
const ATTACH_TO = 0.95;
export const MAX_ROOTS = 24;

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

export interface LaidBough {
  categoryId: number;
  name: string;
  colorIndex: number;
  path: Pt[];
  tip: Pt;
  /** 위쪽(0)에서 잰 각도(라디안). 오른쪽이 +. */
  angle: number;
  /** 가지가 휘는 정도. 지금 배치는 CROWN 에서 뻗는 곧은 가지라 0 이다 */
  curvature: number;
  /** 이 큰 가지 구역(자료 칸들이 놓이는 각도 범위). 앞뒤 구역과는 틈을 두고 떨어져 있다 */
  sectorStart: number;
  sectorEnd: number;
}

export interface TreeLayout {
  trunk: Pt[];
  boughs: LaidBough[];
  branches: LaidBranch[];
  roots: Pt[][];
  ringRadii: number[];
  /** 마디가 놓이기 시작하는 고리의 반지름(CROWN 기준) */
  ring: number;
  nodeCount: number;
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

function sampleArc(origin: Pt, heading: number, curvature: number, length: number, step = 9): Pt[] {
  const out: Pt[] = [];
  const n = Math.max(2, Math.ceil(length / step));
  for (let i = 0; i <= n; i++) out.push(arcPoint(origin, heading, curvature, (length * i) / n));
  return out;
}

/** 줄기 윗끝(왕관) 자리 */
export const CROWN: Pt = { x: 0, y: -TRUNK_HEIGHT };

/** CROWN 에서 angle 방향으로 r 만큼 떨어진 점 */
function polar(angle: number, r: number): Pt {
  return { x: CROWN.x + Math.sin(angle) * r, y: CROWN.y - Math.cos(angle) * r };
}

/** 저장 객체 수에 따른 뿌리 가닥 수(최대 24) */
export function rootCount(objects: number): number {
  return Math.min(MAX_ROOTS, 6 + Math.floor(Math.sqrt(Math.max(0, objects))));
}

function layoutRoots(count: number): Pt[][] {
  const roots: Pt[][] = [];
  for (let i = 0; i < count; i++) {
    const u = count === 1 ? 0.5 : i / (count - 1);
    // 바닥을 좌우로 펼친다: 왼쪽 -80° ~ 오른쪽 +80°(아래 방향 기준)
    const spread = (u - 0.5) * 2 * 1.4;
    const heading = Math.PI + spread * 0.9 + (hash01(i, 11) - 0.5) * 0.12;
    const length = 150 + 230 * hash01(i, 12) + 60 * (1 - Math.abs(u - 0.5) * 2);
    const curve = (hash01(i, 13) - 0.5) * 0.006 + spread * 0.002;
    // 바닥에 눌린 모습: 세로 방향을 줄인다
    const pts = sampleArc({ x: 0, y: 0 }, heading, curve, length).map((p) => ({ x: p.x, y: p.y * 0.42 }));
    roots.push(pts);
  }
  return roots;
}

/** 한 자료 가지: 큰 가지 위 along 거리의 P 에서 고리 위 slot 각도의 S 까지 곡선, 그 뒤로 곧은 방사선. */
function docBranch(doc: YggTreeDocument, categoryId: number, bough: LaidBough, slot: number, along: number, ring: number): LaidBranch {
  const id = doc.document.id;
  // (가) 곡선: 반지름은 고르게, 각도는 smoothstep 으로 큰 가지 각도 -> 칸 각도. 양 끝에서 방사 방향으로 닿는다.
  const turn = slot - bough.angle;
  const steps = Math.max(8, Math.ceil((ring - along + ring * Math.abs(turn)) / 10));
  const path: Pt[] = [];
  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    path.push(polar(bough.angle + turn * u * u * (3 - 2 * u), along + (ring - along) * u));
  }
  let curveLength = 0;
  for (let i = 1; i < path.length; i++) curveLength += Math.hypot(path[i].x - path[i - 1].x, path[i].y - path[i - 1].y);
  // (나) 방사선: 마디는 여기에만 놓인다
  const maxSeq = doc.commits.reduce((m, c) => Math.max(m, c.seq), doc.total_commits);
  const rayLength = NODE_START + Math.max(1, maxSeq) * NODE_STEP + 10;
  const raySteps = Math.max(2, Math.ceil(rayLength / NODE_STEP));
  for (let i = 1; i <= raySteps; i++) path.push(polar(slot, ring + (rayLength * i) / raySteps));
  const nodes: LaidNode[] = doc.commits.map((commit) => {
    const d = NODE_START + (commit.seq - 1) * NODE_STEP;
    const p = polar(slot, ring + d);
    return { commit, x: p.x, y: p.y, s: curveLength + d };
  });
  // 장식 곁가지는 두지 않는다: 전에는 자료마다 1~3개가 옆으로 뻗어 이웃 가지와 마디를 덮었다.
  return { documentId: id, title: doc.document.title, categoryId, path, length: curveLength + rayLength, nodes, twigs: [], phase: hash01(id, 5), width: 1.2 };
}

/**
 * 한 구역의 칸들(왼쪽부터)이 큰 가지에 붙는 자리(큰 가지 길이의 비율). 깃털 순서: 가운데 기준 같은 쪽에서
 * 가운데에서 먼 칸일수록 줄기에 가깝게 붙는다. 그래야 같은 쪽 곡선끼리 엇갈리지 않는다.
 */
function featherAttach(count: number): number[] {
  const out = new Array<number>(count);
  const mid = (count - 1) / 2;
  const left: number[] = [];
  const right: number[] = [];
  for (let j = 0; j < count; j++) (j < mid ? left : right).push(j);
  right.reverse(); // 둘 다 "가운데에서 먼 칸" 부터
  for (const side of [left, right]) {
    side.forEach((j, rank) => {
      out[j] = side.length === 1 ? ATTACH_TO : ATTACH_FROM + ((ATTACH_TO - ATTACH_FROM) * rank) / (side.length - 1);
    });
  }
  return out;
}

export function layoutTree(tree: YggTree): TreeLayout {
  const branches = [...tree.branches].sort((a, b) => a.category.id - b.category.id);
  const n = branches.length;
  const counts = branches.map((b) => b.documents.length);
  const total = counts.reduce((s, c) => s + c, 0);
  // 구역 폭은 자료 수에 비례(최소 몫 보장), 구역 사이에는 칸 ZONE_GAP 개 폭의 틈
  const minShare = Math.max(MIN_SHARE, Math.ceil(total * MIN_SHARE_RATIO));
  const weights = counts.map((c) => Math.max(c, minShare));
  const units = weights.reduce((s, w) => s + w, 0) + ZONE_GAP * Math.max(0, n - 1);
  const unit = units > 0 ? (FAN_HALF * 2) / units : 0;
  // 가장 좁은 자료 칸이 고리에서 SLOT_GAP 이상 되도록 고리 반지름을 정한다
  let narrowest = Infinity;
  weights.forEach((w, i) => {
    if (counts[i] > 0) narrowest = Math.min(narrowest, (w * unit) / counts[i]);
  });
  const ring = Number.isFinite(narrowest) ? Math.max(MIN_RING, SLOT_GAP / narrowest) : MIN_RING;
  const boughLength = ring * BOUGH_REACH;

  const boughs: LaidBough[] = [];
  const laid: LaidBranch[] = [];
  let cursor = -FAN_HALF;
  branches.forEach((b, i) => {
    const start = cursor;
    const end = start + weights[i] * unit;
    cursor = end + ZONE_GAP * unit;
    const angle = (start + end) / 2;
    const path = sampleArc(CROWN, angle, 0, boughLength);
    const bough: LaidBough = {
      categoryId: b.category.id,
      name: b.category.name,
      colorIndex: b.category.color_index,
      path,
      tip: path[path.length - 1],
      angle,
      curvature: 0,
      sectorStart: start,
      sectorEnd: end,
    };
    boughs.push(bough);
    const docs = [...b.documents].sort((x, y) => x.document.id - y.document.id);
    const width = (end - start) / Math.max(1, docs.length);
    const attach = featherAttach(docs.length);
    docs.forEach((doc, j) => laid.push(docBranch(doc, b.category.id, bough, start + width * (j + 0.5), boughLength * attach[j], ring)));
  });

  const trunk = sampleArc({ x: 0, y: 0 }, 0, 0, TRUNK_HEIGHT, 12);
  const roots = layoutRoots(rootCount(tree.storage.objects));
  const ringRadii = [60, 120, 190, 270, 360, 460, 570, 690];

  let minX = -120;
  let maxX = 120;
  let minY = -TRUNK_HEIGHT;
  let maxY = 60;
  const grow = (p: Pt) => {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  };
  boughs.forEach((b) => b.path.forEach(grow));
  laid.forEach((b) => b.path.forEach(grow));
  roots.forEach((r) => r.forEach((p) => grow({ x: p.x * 0.5, y: p.y })));
  return { trunk, boughs, branches: laid, roots, ringRadii, ring, nodeCount: laid.reduce((m, b) => m + b.nodes.length, 0), bounds: { minX, minY, maxX, maxY } };
}
