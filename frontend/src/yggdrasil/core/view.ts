// 화면 확대·이동 계산(순수). 세계 좌표 -> 화면 좌표: screen = world * k + (tx, ty)
import type { BranchLayout, Pt } from "./layout";

export interface View {
  k: number;
  tx: number;
  ty: number;
}

export const MIN_ZOOM = 0.15;
export const MAX_ZOOM = 8;

/** 칸 안의 여백(px): 위쪽은 길 표시·확대 버튼 줄 아래, 좌우·아래는 16px */
export const FIT_PAD = { top: 48, right: 16, bottom: 16, left: 16 };

/** 가지 화면의 처음 보기: 내용이 여백(FIT_PAD) 안에 다 들어오게, maxK 보다 크게 키우지 않고 가운데에 */
export function fitBox(bounds: BranchLayout["bounds"], width: number, height: number, maxK = MAX_ZOOM, pad = FIT_PAD): View {
  const w = Math.max(1, bounds.maxX - bounds.minX);
  const h = Math.max(1, bounds.maxY - bounds.minY);
  const aw = Math.max(1, width - pad.left - pad.right);
  const ah = Math.max(1, height - pad.top - pad.bottom);
  const k = Math.min(maxK, Math.max(MIN_ZOOM, Math.min(aw / w, ah / h)));
  return { k, tx: pad.left + aw / 2 - ((bounds.minX + bounds.maxX) / 2) * k, ty: pad.top + ah / 2 - ((bounds.minY + bounds.maxY) / 2) * k };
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
