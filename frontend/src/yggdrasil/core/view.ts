// 화면 확대·이동 계산(순수). 세계 좌표 -> 화면 좌표: screen = world * k + (tx, ty)
import type { BranchLayout, Pt } from "./layout";

export interface View {
  k: number;
  tx: number;
  ty: number;
}

export const MIN_ZOOM = 0.15;
export const MAX_ZOOM = 8;

/** 가지 전체가 한눈에 들어오는 처음 위치. maxK 보다 크게 키우지 않는다(작은 가지가 터무니없이 커지지 않게) */
export function fitView(bounds: BranchLayout["bounds"], width: number, height: number, margin = 48, maxK = MAX_ZOOM): View {
  const w = Math.max(1, bounds.maxX - bounds.minX);
  const h = Math.max(1, bounds.maxY - bounds.minY);
  const k = Math.min(maxK, Math.max(MIN_ZOOM, Math.min((width - margin * 2) / w, (height - margin * 2) / h)));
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

export function distToSegment(p: Pt, a: Pt, b: Pt): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len2 = dx * dx + dy * dy;
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2));
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy));
}
