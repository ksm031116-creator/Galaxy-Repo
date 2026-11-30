// 카메라 맞춤 계산(FR40 첫 화면, FR45 검색 결과로 날아가기).
import type { Vec3 } from "./types";

export interface Sphere {
  center: Vec3;
  radius: number;
}

export function boundingSphere(points: Float32Array, indices?: ArrayLike<number>): Sphere {
  const n = indices ? indices.length : points.length / 3;
  if (n === 0) return { center: [0, 0, 0], radius: 1 };
  const at = (k: number) => (indices ? indices[k] : k) * 3;
  let minX = Infinity, minY = Infinity, minZ = Infinity;
  let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
  for (let k = 0; k < n; k++) {
    const o = at(k);
    const x = points[o], y = points[o + 1], z = points[o + 2];
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (y < minY) minY = y;
    if (y > maxY) maxY = y;
    if (z < minZ) minZ = z;
    if (z > maxZ) maxZ = z;
  }
  const c: Vec3 = [(minX + maxX) / 2, (minY + maxY) / 2, (minZ + maxZ) / 2];
  let r2 = 0;
  for (let k = 0; k < n; k++) {
    const o = at(k);
    const d = (points[o] - c[0]) ** 2 + (points[o + 1] - c[1]) ** 2 + (points[o + 2] - c[2]) ** 2;
    if (d > r2) r2 = d;
  }
  return { center: c, radius: Math.sqrt(r2) };
}

/** 구가 화면에 다 들어오는 카메라 거리. 좁은 쪽 시야각을 기준으로 한다. */
export function framingDistance(radius: number, fovDeg: number, aspect: number, margin = 1.15): number {
  const vfov = (fovDeg * Math.PI) / 180;
  const hfov = 2 * Math.atan(Math.tan(vfov / 2) * aspect);
  return (radius * margin) / Math.sin(Math.min(vfov, hfov) / 2);
}

export interface FrameOptions {
  fov: number;
  aspect: number;
  minDistance: number;
  margin?: number;
}

export interface FrameTarget {
  target: Vec3;
  distance: number;
}

export function frameTarget(points: Float32Array, indices: ArrayLike<number> | undefined, opts: FrameOptions): FrameTarget {
  const s = boundingSphere(points, indices);
  return {
    target: s.center,
    distance: Math.max(opts.minDistance, framingDistance(s.radius, opts.fov, opts.aspect, opts.margin ?? 1.15)),
  };
}
