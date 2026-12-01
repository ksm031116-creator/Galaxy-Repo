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

export function distToSegment(p: Pt, a: Pt, b: Pt): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len2 = dx * dx + dy * dy;
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2));
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
}
