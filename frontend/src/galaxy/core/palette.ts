// 디자인 기준 문서 §3의 --cat-1 ~ --cat-10 과 §9-2 의 최신성 밝기.
export const CATEGORY_COLORS = [
  "#e69f00",
  "#56b4e9",
  "#00b386",
  "#f0e442",
  "#4c8dff",
  "#ff7a3d",
  "#e58fc4",
  "#a78bfa",
  "#b7c0cc",
  "#c9926b",
] as const;

/** 처리 중(분류 전) 별과 색이 정해지지 않은 카테고리: --cat-9 은회색 */
export const PENDING_COLOR = CATEGORY_COLORS[8];

/** 범례의 모양 기호(색만으로 구분하지 않기 위해). 색 번호와 같은 순서. */
export const CATEGORY_SHAPES = ["●", "■", "▲", "◆", "⬟", "★", "✚", "⬢", "☾", "◌"] as const;

const DAY_MS = 86_400_000;

export function colorForIndex(index: number | null | undefined): string {
  if (index === null || index === undefined || !Number.isFinite(index) || index < 0) return PENDING_COLOR;
  return CATEGORY_COLORS[Math.floor(index) % CATEGORY_COLORS.length];
}

export function hexToRgb(hex: string): [number, number, number] {
  const v = parseInt(hex.slice(1), 16);
  return [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255];
}

/** 0 = 7일 이내, 1 = 30일 이내, 2 = 1년 이내, 3 = 그 이상. 미래/잘못된 값은 가장 새것. */
export function recencyTier(ageMs: number): 0 | 1 | 2 | 3 {
  if (!Number.isFinite(ageMs) || ageMs <= 7 * DAY_MS) return 0;
  if (ageMs <= 30 * DAY_MS) return 1;
  if (ageMs <= 365 * DAY_MS) return 2;
  return 3;
}

const TIER_BRIGHTNESS = [1, 0.8, 0.6, 0.4] as const;
// 화면상 픽셀(기본 6px, 중요 항목 최대 12px 의 범위 안). 최소 2px.
const TIER_SIZE = [11, 9, 7, 5.5] as const;

export function brightnessForAge(ageMs: number): number {
  return TIER_BRIGHTNESS[recencyTier(ageMs)];
}

export function sizeForTier(tier: number): number {
  return TIER_SIZE[Math.min(3, Math.max(0, tier))];
}

/** 처리 중 별: 밝기와 크기 */
export const PENDING_BRIGHTNESS = 0.3;
export const PENDING_SIZE = 6;
