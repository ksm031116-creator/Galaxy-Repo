// 서버가 준 Galaxy 를 그리기 좋은 버퍼로 바꾼다. 위치는 서버 값을 그대로 복사한다(FR43: 클라이언트 배치 없음).
import { PENDING_BRIGHTNESS, PENDING_COLOR, PENDING_SIZE, brightnessForAge, colorForIndex, hexToRgb, recencyTier, sizeForTier } from "./palette";
import type { Galaxy } from "./types";

export interface StarModel {
  count: number;
  positions: Float32Array; // x,y,z
  colors: Float32Array; // r,g,b (0..1)
  baseBrightness: Float32Array;
  baseSize: Float32Array; // 화면상 픽셀
  categoryId: Int32Array;
  docIds: Int32Array;
  pending: Uint8Array;
  /** 7일 이내의 완료 별만 1: 느린 맥박을 줄 별 */
  recent: Uint8Array;
  idToIndex: Map<number, number>;
}

export function buildStarModel(galaxy: Galaxy, nowMs: number): StarModel {
  const n = galaxy.stars.length;
  const colorIndex = new Map(galaxy.categories.map((c) => [c.id, c.color_index]));
  const m: StarModel = {
    count: n,
    positions: new Float32Array(n * 3),
    colors: new Float32Array(n * 3),
    baseBrightness: new Float32Array(n),
    baseSize: new Float32Array(n),
    categoryId: new Int32Array(n),
    docIds: new Int32Array(n),
    pending: new Uint8Array(n),
    recent: new Uint8Array(n),
    idToIndex: new Map(),
  };
  for (let i = 0; i < n; i++) {
    const s = galaxy.stars[i];
    m.positions[i * 3] = s.position[0];
    m.positions[i * 3 + 1] = s.position[1];
    m.positions[i * 3 + 2] = s.position[2];
    const hex = s.pending || !colorIndex.has(s.category_id) ? PENDING_COLOR : colorForIndex(colorIndex.get(s.category_id));
    const rgb = hexToRgb(hex);
    m.colors[i * 3] = rgb[0];
    m.colors[i * 3 + 1] = rgb[1];
    m.colors[i * 3 + 2] = rgb[2];
    const age = nowMs - Date.parse(s.created_at);
    if (s.pending) {
      m.baseBrightness[i] = PENDING_BRIGHTNESS;
      m.baseSize[i] = PENDING_SIZE;
      m.pending[i] = 1;
    } else {
      m.baseBrightness[i] = brightnessForAge(age);
      m.baseSize[i] = sizeForTier(recencyTier(age));
      m.recent[i] = recencyTier(age) === 0 ? 1 : 0;
    }
    m.categoryId[i] = s.category_id;
    m.docIds[i] = s.document_id;
    m.idToIndex.set(s.document_id, i);
  }
  return m;
}
