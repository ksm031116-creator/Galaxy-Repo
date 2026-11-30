// 별 고르기: 모든 별을 화면 좌표로 옮겨 놓고(카메라가 바뀔 때만) 마우스와 가장 가까운 별을 찾는다.
// 5,000개까지는 선형 탐색으로 충분하다(설계 §9.3). 렌더 루프에서 할당하지 않는다.

/** viewProj: 열 우선 4x4 행렬(three 의 Matrix4.elements). out 은 별마다 x, y, w(3칸). w <= 0 이면 카메라 뒤. */
export function projectPoints(positions: Float32Array, viewProj: ArrayLike<number>, width: number, height: number, out: Float32Array): Float32Array {
  const m = viewProj;
  const n = positions.length / 3;
  for (let i = 0; i < n; i++) {
    const x = positions[i * 3], y = positions[i * 3 + 1], z = positions[i * 3 + 2];
    const w = m[3] * x + m[7] * y + m[11] * z + m[15];
    const o = i * 3;
    if (w <= 1e-6) {
      out[o] = 0;
      out[o + 1] = 0;
      out[o + 2] = w <= 0 ? w : -1e-6;
      continue;
    }
    const cx = (m[0] * x + m[4] * y + m[8] * z + m[12]) / w;
    const cy = (m[1] * x + m[5] * y + m[9] * z + m[13]) / w;
    out[o] = (cx * 0.5 + 0.5) * width;
    out[o + 1] = (1 - (cy * 0.5 + 0.5)) * height;
    out[o + 2] = w;
  }
  return out;
}

/** 마우스(mx,my)에서 radius 픽셀 안의 가장 가까운 별 번호, 없으면 -1. 거리가 같으면 카메라에 가까운 별. */
export function pickNearest(screen: Float32Array, count: number, mx: number, my: number, radius: number, hidden?: Uint8Array | null): number {
  const r2 = radius * radius;
  let best = -1;
  let bestD = Infinity;
  let bestW = Infinity;
  for (let i = 0; i < count; i++) {
    const o = i * 3;
    const w = screen[o + 2];
    if (w <= 0) continue;
    if (hidden && hidden[i]) continue;
    const dx = screen[o] - mx;
    const dy = screen[o + 1] - my;
    const d = dx * dx + dy * dy;
    if (d > r2) continue;
    if (d < bestD - 0.5 || (d <= bestD + 0.5 && w < bestW)) {
      best = i;
      bestD = d;
      bestW = w;
    }
  }
  return best;
}
