// 호버·선택·검색·범례 상태에서 별마다의 밝기/크기/링 표시를 계산한다. 출력 버퍼를 재사용한다(할당 없음).
import type { StarModel } from "./model";

export interface HighlightState {
  hover: number; // 별 번호, 없으면 -1
  selected: number;
  matchMask: Uint8Array | null; // null = 검색 안 함
  focusMask: Uint8Array | null; // 범례에서 강조한 카테고리
  hiddenMask: Uint8Array | null; // 범례에서 숨긴 카테고리
  /** 초점 카테고리 밖의 별(1 = 흐리게, FR118). 초점이 없으면 null. 없애지는 않는다. */
  dimMask?: Uint8Array | null;
  /** 타임랩스에서 막 태어난 별(1 = 가장 밝고 크게, FR119). 숨김이 이긴다. */
  freshMask?: Uint8Array | null;
}

/** flag: 0 보통, 1 흰 링(호버/검색 일치), 2 선택 링, 3 처리 중(속 빈 링) */
export interface HighlightOutput {
  brightness: Float32Array;
  scale: Float32Array;
  flag: Float32Array;
}

export const HOVER_SCALE = 1.5;
export const MATCH_SCALE = 1.4;
export const DIM_OTHER_CATEGORY = 0.4;
export const DIM_SEARCH = 0.25;
/** 초점 카테고리 밖의 별 밝기 배율: 어디에 있는지 알 수 있을 만큼만 남긴다 */
export const DIM_OUTSIDE_FOCUS = 0.12;

export function createHighlightOutput(count: number): HighlightOutput {
  return { brightness: new Float32Array(count), scale: new Float32Array(count), flag: new Float32Array(count) };
}

export function maskForCategories(model: StarModel, ids: ReadonlySet<number>): Uint8Array {
  const mask = new Uint8Array(model.count);
  for (let i = 0; i < model.count; i++) if (ids.has(model.categoryId[i])) mask[i] = 1;
  return mask;
}

export function matchMaskFromIds(model: StarModel, documentIds: Iterable<number>): Uint8Array {
  const mask = new Uint8Array(model.count);
  for (const id of documentIds) {
    const i = model.idToIndex.get(id);
    if (i !== undefined) mask[i] = 1;
  }
  return mask;
}

export function computeHighlight(model: StarModel, st: HighlightState, out: HighlightOutput): void {
  const hoverCat = st.hover >= 0 ? model.categoryId[st.hover] : -1;
  for (let i = 0; i < model.count; i++) {
    let b = model.baseBrightness[i];
    let s = 1;
    let f = model.pending[i] ? 3 : 0;

    if (st.focusMask && !st.focusMask[i]) b *= DIM_OTHER_CATEGORY;
    if (st.dimMask && st.dimMask[i]) b *= DIM_OUTSIDE_FOCUS;
    if (st.matchMask) {
      if (st.matchMask[i]) {
        b = 1;
        s = MATCH_SCALE;
        f = 1;
      } else {
        b = DIM_SEARCH;
      }
    }
    if (st.freshMask && st.freshMask[i]) {
      b = 1;
      s = Math.max(s, MATCH_SCALE);
    }
    if (hoverCat >= 0 && model.categoryId[i] !== hoverCat) b *= DIM_OTHER_CATEGORY;
    if (i === st.hover) {
      s = HOVER_SCALE;
      f = 1;
    }
    if (i === st.selected) {
      s = HOVER_SCALE;
      f = 2;
    }
    if (st.hiddenMask && st.hiddenMask[i]) b = 0;

    out.brightness[i] = b;
    out.scale[i] = s;
    out.flag[i] = f;
  }
}
