// 은하 타임랩스(FR119): 별이 태어난 때(born_at, 없으면 created_at) 순서로 은하가 자라는 모습을 계산한다.
// 별 번호는 galaxy.stars 의 순서(= StarModel 번호)와 같다. three.js 를 쓰지 않는다.
import type { Galaxy } from "./types";

export interface Timelapse {
  /** 별마다 태어난 때(ms). 날짜를 읽을 수 없는 별은 -Infinity(늘 보인다). */
  born: Float64Array;
  /** 가장 먼저 태어난 때 */
  start: number;
  /** 가장 늦게 태어난 때 */
  end: number;
}

/** 읽을 수 있는 날짜가 하나도 없으면 재생할 것이 없으므로 null */
export function buildTimelapse(galaxy: Galaxy): Timelapse | null {
  const born = new Float64Array(galaxy.stars.length);
  let start = Infinity;
  let end = -Infinity;
  galaxy.stars.forEach((s, i) => {
    const t = Date.parse(s.born_at ?? s.created_at);
    if (Number.isFinite(t)) {
      born[i] = t;
      if (t < start) start = t;
      if (t > end) end = t;
    } else {
      born[i] = -Infinity;
    }
  });
  return Number.isFinite(start) ? { born, start, end } : null;
}

/** 진행(0~1)을 기준 시각으로 바꾼다 */
export function cutoffAt(tl: Timelapse, progress: number): number {
  const p = Math.min(1, Math.max(0, progress));
  return tl.start + (tl.end - tl.start) * p;
}

/** 기준 시각에 아직 태어나지 않은 별 = 1 */
export function unbornMask(tl: Timelapse, cutoff: number): Uint8Array {
  const mask = new Uint8Array(tl.born.length);
  for (let i = 0; i < tl.born.length; i++) if (tl.born[i] > cutoff) mask[i] = 1;
  return mask;
}

/** 기준 시각 바로 전(window ms 안)에 태어난 별 = 1. 재생 중에 막 생긴 별을 반짝이게 한다. */
export function freshMask(tl: Timelapse, cutoff: number, window: number): Uint8Array {
  const mask = new Uint8Array(tl.born.length);
  for (let i = 0; i < tl.born.length; i++) if (tl.born[i] <= cutoff && tl.born[i] > cutoff - window) mask[i] = 1;
  return mask;
}

export function bornCount(tl: Timelapse, cutoff: number): number {
  let n = 0;
  for (let i = 0; i < tl.born.length; i++) if (tl.born[i] <= cutoff) n++;
  return n;
}

/** 숨김 둘(범례 숨김, 아직 안 태어남)을 합친다. 한쪽이 없으면 다른 쪽을 그대로 돌려준다. */
export function orMasks(a: Uint8Array | null, b: Uint8Array | null): Uint8Array | null {
  if (!a) return b;
  if (!b) return a;
  const out = new Uint8Array(a.length);
  for (let i = 0; i < a.length; i++) out[i] = a[i] | b[i];
  return out;
}
