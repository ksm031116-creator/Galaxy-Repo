// 나무 배치(순수 계산). 같은 입력이면 언제나 같은 그림이 나오고, 화면·시간·무작위에 기대지 않는다.
//
// 배치 규칙(안정성):
//  - 큰 가지(카테고리)는 카테고리 번호 순으로 부채꼴을 똑같이 나눈 칸의 한가운데로 뻗는다. 칸은 서로 겹치지 않는다.
//    부채꼴은 위쪽으로 모은다: 가장 바깥 가지도 위에서 약 72° 이상 눕지 않고, 바깥 가지일수록 끝이 위로 휘어 오른다.
//    (카테고리가 새로 생기면 칸이 다시 나뉜다. 자료만 늘 때는 큰 가지가 움직이지 않는다.)
//  - 자료 가지는 자료 번호의 해시에서 출발 위치·각도·휘어짐이 정해진다. 칸 안에서의 각도는 "몇 번째 자료인가"의 황금비 수열이라
//    새 자료(번호가 가장 큰 것)는 기존 가지를 움직이지 않고 끼어든다.
//  - 가지는 일정한 휘어짐의 호(arc)라서 길이로 자리를 정한다: 마디 k(그 자료 안의 순서 seq)는 항상 같은 거리 d0 + (seq-1)*step 에 있다.
//    변경이 생기면 가지 끝에 마디가 하나 더 붙을 뿐 앞의 마디는 그대로다.
import type { Commit, YggTree, YggTreeDocument } from "../../shared/api/types";

export interface Pt {
  x: number;
  y: number;
}

export const NODE_START = 34;
export const NODE_STEP = 15;
export const TRUNK_HEIGHT = 170;
export const BOUGH_LENGTH = 300;
/** 가장 바깥 큰 가지가 위쪽에서 벌어지는 최대 각도(라디안, 약 72°). 이보다 벌어지면 가지 끝이 아래로 처져 보인다. */
export const MAX_OUTER_ANGLE = 1.26;
/** 바깥 가지일수록 끝이 위로 휘어 오르는 정도(가장 바깥 가지가 끝에서 약 22° 더 일어선다) */
const UPSWEEP = 0.0013;
/** 자료 가지도 옆으로 누울수록 위로 휘어 오른다. 변경이 많아 긴 가지가 옆으로만 길게 뻗는 것을 막는다 */
const DOC_UPSWEEP = 0.0017;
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
  /** 가지가 휘는 정도. 자료 가지가 붙는 자리를 구할 때 같은 값을 써야 한다 */
  curvature: number;
  sectorStart: number;
  sectorEnd: number;
}

export interface TreeLayout {
  trunk: Pt[];
  boughs: LaidBough[];
  branches: LaidBranch[];
  roots: Pt[][];
  ringRadii: number[];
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

const PHI = 0.6180339887498949;

/** 일정하게 휘는 호 위의 점. 각도는 위쪽에서 잰 값(오른쪽 +), 화면 y 는 아래가 +. */
export function arcPoint(origin: Pt, heading: number, curvature: number, s: number): Pt {
  if (Math.abs(curvature) < 1e-7) return { x: origin.x + Math.sin(heading) * s, y: origin.y - Math.cos(heading) * s };
  const th = heading + curvature * s;
  return { x: origin.x + (Math.cos(heading) - Math.cos(th)) / curvature, y: origin.y - (Math.sin(th) - Math.sin(heading)) / curvature };
}

export function arcHeading(heading: number, curvature: number, s: number): number {
  return heading + curvature * s;
}

function sampleArc(origin: Pt, heading: number, curvature: number, length: number, step = 9): Pt[] {
  const out: Pt[] = [];
  const n = Math.max(2, Math.ceil(length / step));
  for (let i = 0; i <= n; i++) out.push(arcPoint(origin, heading, curvature, (length * i) / n));
  return out;
}

/** 줄기 윗끝(왕관) 자리 */
export const CROWN: Pt = { x: 0, y: -TRUNK_HEIGHT };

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

function docBranch(doc: YggTreeDocument, categoryId: number, bough: LaidBough, index: number): LaidBranch {
  const id = doc.document.id;
  const half = (bough.sectorEnd - bough.sectorStart) / 2;
  // 칸 안의 각도: 황금비 수열이라 새 자료가 늘어도 앞의 값은 그대로다
  const u = ((index * PHI) % 1) * 2 - 1;
  const t = 0.22 + 0.7 * ((index * 0.7548776662466927 + hash01(id, 1) * 0.15) % 1);
  const along = BOUGH_LENGTH * t;
  const origin = arcPoint(CROWN, bough.angle, bough.curvature, along);
  const boughHeading = arcHeading(bough.angle, bough.curvature, along);
  const heading = boughHeading + u * half * 0.85 + (hash01(id, 2) - 0.5) * 0.12;
  // 흔들림은 작게(가지가 길어도 방향이 뒤집히지 않게), 누운 만큼 위로 휘어 오르게
  const curvature = (hash01(id, 3) - 0.5) * 0.0014 - (heading / MAX_OUTER_ANGLE) * DOC_UPSWEEP;
  const maxSeq = doc.commits.reduce((m, c) => Math.max(m, c.seq), doc.total_commits);
  const length = NODE_START + Math.max(1, maxSeq) * NODE_STEP + 10;
  const path = sampleArc(origin, heading, curvature, length);
  const nodes: LaidNode[] = doc.commits.map((commit) => {
    const s = NODE_START + (commit.seq - 1) * NODE_STEP;
    const p = arcPoint(origin, heading, curvature, s);
    return { commit, x: p.x, y: p.y, s };
  });
  // 번개처럼 가는 곁가지(자료 번호에서 정해진 자리, 갯수는 길이에 따라 달라지지만 앞의 것은 그대로)
  const twigs: Pt[][] = [];
  const twigCount = Math.min(3, 1 + Math.floor(length / 120));
  for (let k = 0; k < twigCount; k++) {
    const at = (0.3 + 0.55 * hash01(id, 20 + k)) * Math.min(length, 140);
    const base = arcPoint(origin, heading, curvature, at);
    const dir = arcHeading(heading, curvature, at) + (hash01(id, 30 + k) < 0.5 ? -1 : 1) * (0.5 + 0.6 * hash01(id, 40 + k));
    const pts: Pt[] = [base];
    let cur = base;
    let d = dir;
    for (let j = 0; j < 4; j++) {
      d += (hash01(id, 50 + k * 7 + j) - 0.5) * 1.1;
      cur = { x: cur.x + Math.sin(d) * 9, y: cur.y - Math.cos(d) * 9 };
      pts.push(cur);
    }
    twigs.push(pts);
  }
  return { documentId: id, title: doc.document.title, categoryId, path, length, nodes, twigs, phase: hash01(id, 5), width: 1.2 };
}

/** 카테고리 번호에서 정해지는 작은 흔들림. 위로 휘어 오르는 성분은 가지의 각도에서 따로 더한다. */
function boughWobble(categoryId: number): number {
  return (hash01(categoryId, 7) - 0.5) * 0.0012;
}


export function layoutTree(tree: YggTree): TreeLayout {
  const branches = [...tree.branches].sort((a, b) => a.category.id - b.category.id);
  const n = Math.max(1, branches.length);
  // 전체 부채꼴 폭(라디안). 가지가 적을 때는 좁게, 많아도 가장 바깥 가지의 가운데가 MAX_OUTER_ANGLE 을 넘지 않게 한다.
  // (전에는 258°까지 벌어져, 가지가 6개를 넘으면 양 끝 가지가 수평보다 아래를 향했다.)
  const natural = 0.9 + n * 0.6;
  const outer = n === 1 ? 0 : Math.min(MAX_OUTER_ANGLE, (natural / 2) * (1 - 1 / n));
  const span = n === 1 ? natural : (outer * 2 * n) / (n - 1);
  const sector = span / n;
  const boughs: LaidBough[] = [];
  const laid: LaidBranch[] = [];
  branches.forEach((b, i) => {
    const center = -span / 2 + sector * (i + 0.5);
    const angle = n === 1 ? 0 : center;
    // 바깥으로 누운 가지일수록 끝이 위쪽(각도 0)으로 휘어 오른다
    const curvature = boughWobble(b.category.id) - (angle / MAX_OUTER_ANGLE) * UPSWEEP;
    const path = sampleArc(CROWN, angle, curvature, BOUGH_LENGTH);
    const bough: LaidBough = {
      categoryId: b.category.id,
      name: b.category.name,
      colorIndex: b.category.color_index,
      path,
      tip: path[path.length - 1],
      angle,
      curvature,
      sectorStart: center - sector / 2,
      sectorEnd: center + sector / 2,
    };
    boughs.push(bough);
    [...b.documents]
      .sort((x, y) => x.document.id - y.document.id)
      .forEach((doc, index) => laid.push(docBranch(doc, b.category.id, bough, index)));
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
  return { trunk, boughs, branches: laid, roots, ringRadii, nodeCount: laid.reduce((m, b) => m + b.nodes.length, 0), bounds: { minX, minY, maxX, maxY } };
}
