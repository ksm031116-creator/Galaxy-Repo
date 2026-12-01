// 화면 확대·이동 계산(순수). 세계 좌표 -> 화면 좌표: screen = world * k + (tx, ty)
import type { Pt, TreeLayout } from "./layout";

export interface View {
  k: number;
  tx: number;
  ty: number;
}

export const MIN_ZOOM = 0.15;
export const MAX_ZOOM = 8;

/** 나무 전체가 한눈에 들어오는 처음 위치 */
export function fitView(bounds: TreeLayout["bounds"], width: number, height: number, margin = 48): View {
  const w = Math.max(1, bounds.maxX - bounds.minX);
  const h = Math.max(1, bounds.maxY - bounds.minY);
  const k = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.min((width - margin * 2) / w, (height - margin * 2) / h)));
  return { k, tx: width / 2 - ((bounds.minX + bounds.maxX) / 2) * k, ty: height / 2 - ((bounds.minY + bounds.maxY) / 2) * k };
}

export function toScreen(v: View, p: Pt): Pt {
  return { x: p.x * v.k + v.tx, y: p.y * v.k + v.ty };
}

export function toWorld(v: View, p: Pt): Pt {
  return { x: (p.x - v.tx) / v.k, y: (p.y - v.ty) / v.k };
}

/** (cx, cy) 화면 점을 고정한 채 배율을 factor 배 한다 */
export function zoomAt(v: View, factor: number, cx: number, cy: number): View {
  const k = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.k * factor));
  const f = k / v.k;
  return { k, tx: cx - (cx - v.tx) * f, ty: cy - (cy - v.ty) * f };
}

/**
 * 왼쪽부터 놓인 이름표들(화면 x)의 높이 단(0 이 가장 낮다). 같은 단의 앞 이름표와 minGap 보다 가까우면 한 단 위로 올린다(최대 3단).
 */
export function labelLevels(xs: number[], minGap: number): number[] {
  const lastX: number[] = [];
  return xs.map((x, i) => {
    let level = 0;
    while (level < 3 && lastX[level] !== undefined && x - lastX[level] < minGap) level++;
    if (level === 3) level = i % 3;
    lastX[level] = x;
    return level;
  });
}

/**
 * 이름표 자리(화면 px, 가운데 아래 기준) 정하기: 앞서 놓인 이름표(w×h 칸)와 겹치면 겹치지 않을 때까지 한 칸씩 위로 올린다.
 * 아래쪽 이름표부터 놓아 위로 비켜 서게 한다. 혼자 떨어진 이름표는 제자리.
 */
export function placeLabels(anchors: Pt[], w: number, h: number): Pt[] {
  const out: Pt[] = anchors.map((p) => ({ ...p }));
  const order = anchors.map((_, i) => i).sort((a, b) => anchors[b].y - anchors[a].y || anchors[a].x - anchors[b].x);
  const placed: Pt[] = [];
  for (const i of order) {
    const p = out[i];
    for (let tries = 0; tries < 40 && placed.some((q) => Math.abs(q.x - p.x) < w && Math.abs(q.y - p.y) < h); tries++) {
      // 겹친 이름표 바로 위로
      const top = Math.min(...placed.filter((q) => Math.abs(q.x - p.x) < w && Math.abs(q.y - p.y) < h).map((q) => q.y));
      p.y = top - h;
    }
    placed.push(p);
  }
  return out;
}

/** 곁가지 이름표 하나의 자리(화면 px). (x,y) 네모 가운데, (ax,ay) 곁가지 위의 앵커, line 이면 앵커까지 가는 선을 긋는다 */
export interface LabelSpot {
  x: number;
  y: number;
  w: number;
  h: number;
  ax: number;
  ay: number;
  line: boolean;
}

export const LABEL_H = 20;
const LABEL_MAX_W = 140;
/** 이름표 너비 어림(12px 굵은 글씨, 한글 12px·그 밖 7px, 좌우 여백). .ygg-label 의 최대 너비에서 말줄임한다 */
export function labelWidth(name: string): number {
  let w = 14;
  for (const ch of name) w += ch.charCodeAt(0) > 0x2e80 ? 12.5 : 7.5;
  return Math.min(LABEL_MAX_W, Math.ceil(w));
}

/** 앵커에서 이름표 네모 가장자리까지의 거리 */
const gapOf = (s: Omit<LabelSpot, "line">) => Math.max(0, Math.abs(s.x - s.ax) - s.w / 2, Math.abs(s.y - s.ay) - s.h / 2);

/** 선분 ab 가 네모(margin 만큼 넓힌)를 지나는가(리앙-바스키 자르기) */
function segHitsBox(a: Pt, b: Pt, s: { x: number; y: number; w: number; h: number }, margin: number): boolean {
  const x0 = s.x - s.w / 2 - margin;
  const x1 = s.x + s.w / 2 + margin;
  const y0 = s.y - s.h / 2 - margin;
  const y1 = s.y + s.h / 2 + margin;
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  let t0 = 0;
  let t1 = 1;
  for (const [p, q] of [
    [-dx, a.x - x0],
    [dx, x1 - a.x],
    [-dy, a.y - y0],
    [dy, y1 - a.y],
  ]) {
    if (p === 0) {
      if (q < 0) return false;
      continue;
    }
    const r = q / p;
    if (p < 0) t0 = Math.max(t0, r);
    else t1 = Math.min(t1, r);
    if (t0 > t1) return false;
  }
  return true;
}

/** 이름표를 놓아 볼 자리: 곁가지 큰 가지를 따라 이 비율 지점, 바깥쪽 먼저, 가지 굵기 반에서 이만큼 띄워 */
const SPOT_AT = [0.5, 0.65, 0.35, 0.8, 0.2, 0.92];
const SPOT_GAP = [12, 26, 40, 50];
/** 가지에 수직인 자리가 모두 막혔을 때 앵커 둘레 여덟 방향도 본다 */
const COMPASS = Array.from({ length: 8 }, (_, i) => [Math.cos((i * Math.PI) / 4), Math.sin((i * Math.PI) / 4)]);

/**
 * 곁가지 이름표 자리(layout.boughs 순서). 자기 곁가지의 큰 가지 옆, 원가지에서 먼 바깥쪽에 굵기 반 + 12px 띄워 놓는다.
 * 후보(지점 0.5 → 0.65 → 0.35 → 0.8, 바깥 → 안쪽, 띄움 12 → 26 → 40px)를 차례로 보아 다른 이름표와 겹치지 않고,
 * 마디를 가리지 않고, 갈림 자리·원가지·다른 큰 가지 위가 아닌 첫 자리를 고른다. 모두 막혔으면 둘레 여덟 방향도 보고,
 * 그래도 마디를 피할 수 없으면(작게 볼 때 빽빽한 가지) 마디를 가장 적게 가리는 자리를 고른다. 자료가 많은 곁가지부터 고른다.
 */
/** avoid: 화면 위에 떠 있는 카드(범례·저장 공간) 네모(가운데 x,y 와 w,h). 이름표는 그 밑에 놓이지 않는다 */
export function placeBoughLabels(layout: TreeLayout, v: View, avoid: Array<{ x: number; y: number; w: number; h: number }> = []): LabelSpot[] {
  const S = (p: Pt) => toScreen(v, p);
  const nodes = layout.branches.flatMap((b) => b.nodes.map((n) => S(n)));
  const forks = layout.boughs.map((b) => S(b.path[0]));
  const trunk = layout.trunk.map(S);
  const lines: Pt[][] = [...layout.boughs.map((b) => b.path.map(S)), ...layout.limbs.map((b) => b.path.map(S))];
  const out: LabelSpot[] = new Array(layout.boughs.length);
  const placed: LabelSpot[] = [];
  const order = layout.boughs.map((_, i) => i).sort((a, b) => layout.boughs[b].documents - layout.boughs[a].documents || a - b);
  const overlaps = (s: LabelSpot, o: LabelSpot) => Math.abs(s.x - o.x) < (s.w + o.w) / 2 + 2 && Math.abs(s.y - o.y) < (s.h + o.h) / 2 + 2;
  for (const i of order) {
    const b = layout.boughs[i];
    const path = b.path.map(S);
    const w = labelWidth(b.name);
    const h = LABEL_H;
    const seg: number[] = [];
    let total = 0;
    for (let k = 1; k < path.length; k++) {
      seg.push(Math.hypot(path[k].x - path[k - 1].x, path[k].y - path[k - 1].y));
      total += seg[k - 1];
    }
    const lean = Math.sign(path[path.length - 1].x - path[0].x) || 1;
    const candidates: LabelSpot[] = [];
    const anchors: Array<{ A: Pt; half: number }> = [];
    for (const f of SPOT_AT) {
      // 지점 f 의 앵커와 그 구간의 방향
      let k = 0;
      let acc = 0;
      while (k < seg.length - 1 && acc + seg[k] < f * total) acc += seg[k++];
      const u = seg[k] > 0 ? (f * total - acc) / seg[k] : 0;
      const A = { x: path[k].x + (path[k + 1].x - path[k].x) * u, y: path[k].y + (path[k + 1].y - path[k].y) * u };
      const tx = seg[k] > 0 ? (path[k + 1].x - path[k].x) / seg[k] : 0;
      const ty = seg[k] > 0 ? (path[k + 1].y - path[k].y) / seg[k] : -1;
      let nx = -ty;
      let ny = tx;
      if (nx * lean < 0 || (nx === 0 && ny > 0)) {
        nx = -nx;
        ny = -ny;
      }
      const half = b.widths[Math.min(b.widths.length - 1, k + 1)] / 2;
      const dirs = [
        [nx, ny],
        [-nx, -ny],
      ];
      for (const [dx, dy] of dirs)
        for (const gap of SPOT_GAP) {
          const ext = Math.abs(dx) * (w / 2) + Math.abs(dy) * (h / 2);
          const d = half + gap + ext;
          const s = { x: A.x + dx * d, y: A.y + dy * d, w, h, ax: A.x, ay: A.y };
          candidates.push({ ...s, line: gapOf(s) > 16 });
        }
      anchors.push({ A, half });
    }
    for (const { A, half } of anchors)
      for (const [dx, dy] of COMPASS)
        for (const gap of SPOT_GAP) {
          const ext = Math.abs(dx) * (w / 2) + Math.abs(dy) * (h / 2);
          const d = half + gap + ext;
          const s = { x: A.x + dx * d, y: A.y + dy * d, w, h, ax: A.x, ay: A.y };
          candidates.push({ ...s, line: gapOf(s) > 16 });
        }
    const covered = (s: LabelSpot) => nodes.reduce((n, p) => n + (Math.abs(p.x - s.x) < s.w / 2 + 2 && Math.abs(p.y - s.y) < s.h / 2 + 2 ? 1 : 0), 0);
    const apart = (s: LabelSpot) =>
      !placed.some((o) => overlaps(s, o)) &&
      !avoid.some((o) => Math.abs(s.x - o.x) < (s.w + o.w) / 2 + 2 && Math.abs(s.y - o.y) < (s.h + o.h) / 2 + 2) &&
      !forks.some((p) => Math.abs(p.x - s.x) < s.w / 2 + 4 && Math.abs(p.y - s.y) < s.h / 2 + 4) &&
      !trunk.some((p, k) => k > 0 && segHitsBox(trunk[k - 1], p, s, 2));
    const crossesLimb = (s: LabelSpot) => lines.some((l) => l.some((p, k) => k > 0 && segHitsBox(l[k - 1], p, s, 2)));
    // 1) 모든 조건 2) 다른 큰 가지 선은 걸쳐도 됨 3) 마디를 가장 적게 가리는 자리(작게 볼 때 가지가 빽빽하면 빈자리가 없다)
    //    갈림·원가지·다른 이름표는 언제나 피한다. 그래도 없으면 이름표끼리만 안 겹치는 첫 자리
    const ok = candidates.filter(apart);
    let pick = ok.find((s) => !crossesLimb(s) && covered(s) === 0) ?? ok.find((s) => covered(s) === 0);
    if (!pick && ok.length) pick = ok.reduce((a, b) => (covered(b) < covered(a) ? b : a));
    pick ??= candidates.find((s) => !placed.some((o) => overlaps(s, o))) ?? candidates[0];
    out[i] = pick;
    placed.push(pick);
  }
  return out;
}

export function distToSegment(p: Pt, a: Pt, b: Pt): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len2 = dx * dx + dy * dy;
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2));
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
}
