import { describe, expect, it } from "vitest";
import { boundingSphere, frameTarget, framingDistance } from "../../src/galaxy/core/framing";
import { pickNearest, projectPoints } from "../../src/galaxy/core/picking";

// column-major. 단위 행렬: 월드 = 클립, w = 1
const IDENTITY = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
// w = -z 인 단순 원근
const PERSPECTIVE = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, -1, 0, 0, 0, 0]);

describe("framing", () => {
  it("bounding sphere of one point has radius 0 at that point", () => {
    const s = boundingSphere(new Float32Array([1, 2, 3]));
    expect(s.center).toEqual([1, 2, 3]);
    expect(s.radius).toBe(0);
  });

  it("bounding sphere contains every point", () => {
    const pts = new Float32Array([-10, 0, 0, 10, 0, 0, 0, 5, 0, 0, 0, -7]);
    const s = boundingSphere(pts);
    for (let i = 0; i < pts.length; i += 3) {
      const d = Math.hypot(pts[i] - s.center[0], pts[i + 1] - s.center[1], pts[i + 2] - s.center[2]);
      expect(d).toBeLessThanOrEqual(s.radius + 1e-4);
    }
  });

  it("restricts to a subset of indices", () => {
    const pts = new Float32Array([0, 0, 0, 100, 0, 0, 2, 0, 0]);
    const s = boundingSphere(pts, [0, 2]);
    expect(s.radius).toBeCloseTo(1);
    expect(s.center[0]).toBeCloseTo(1);
  });

  it("empty input gives a unit sphere at the origin", () => {
    expect(boundingSphere(new Float32Array(0))).toEqual({ center: [0, 0, 0], radius: 1 });
  });

  it("framing distance makes the sphere fit the narrower field of view", () => {
    const wide = framingDistance(10, 50, 2, 1);
    const tall = framingDistance(10, 50, 0.5, 1);
    expect(tall).toBeGreaterThan(wide);
    expect(wide).toBeCloseTo(10 / Math.sin((25 * Math.PI) / 180), 3);
  });

  it("clamps the distance so a single match does not zoom to nothing", () => {
    const t = frameTarget(new Float32Array([5, 5, 5]), [0], { fov: 50, aspect: 1.6, minDistance: 12 });
    expect(t.distance).toBeGreaterThanOrEqual(12);
    expect(t.target).toEqual([5, 5, 5]);
  });

  it("frames all matches", () => {
    const pts = new Float32Array([-20, 0, 0, 20, 0, 0, 0, 100, 0]);
    const t = frameTarget(pts, [0, 1], { fov: 50, aspect: 1.6, minDistance: 1 });
    expect(t.target[0]).toBeCloseTo(0);
    expect(t.distance).toBeGreaterThan(20);
  });
});

describe("projectPoints", () => {
  it("maps ndc to pixels with y flipped; w stored in the third slot", () => {
    const out = new Float32Array(9);
    projectPoints(new Float32Array([0, 0, 0, 1, 1, 0, -1, -1, 0]), IDENTITY, 200, 100, out);
    expect([out[0], out[1], out[2]]).toEqual([100, 50, 1]);
    expect([out[3], out[4]]).toEqual([200, 0]);
    expect([out[6], out[7]]).toEqual([0, 100]);
  });

  it("marks points behind the camera with w <= 0", () => {
    const behind = new Float32Array(3);
    projectPoints(new Float32Array([0, 0, 5]), PERSPECTIVE, 200, 100, behind);
    expect(behind[2]).toBeLessThanOrEqual(0);
  });

  it("does not allocate: writes into the given buffer and returns it", () => {
    const out = new Float32Array(3);
    expect(projectPoints(new Float32Array([0, 0, 0]), IDENTITY, 10, 10, out)).toBe(out);
  });
});

describe("pickNearest", () => {
  const screen = new Float32Array([10, 10, 1, 50, 50, 1, 52, 50, 1, 500, 500, -1]);
  it("returns the nearest star inside the radius", () => {
    expect(pickNearest(screen, 4, 51, 50, 12)).toBe(1);
    expect(pickNearest(screen, 4, 53, 50, 12)).toBe(2);
  });
  it("returns -1 when nothing is close enough", () => {
    expect(pickNearest(screen, 4, 300, 300, 12)).toBe(-1);
  });
  it("skips points behind the camera or hidden by mask", () => {
    expect(pickNearest(screen, 4, 500, 500, 12)).toBe(-1);
    const hidden = new Uint8Array([0, 1, 0, 0]);
    expect(pickNearest(screen, 4, 51, 50, 12, hidden)).toBe(2);
  });
  it("prefers the nearer star (smaller w) when pixel distance ties", () => {
    const s = new Float32Array([50, 50, 9, 50, 50, 2]);
    expect(pickNearest(s, 2, 50, 50, 10)).toBe(1);
  });
  it("stays fast for 5000 stars", () => {
    const n = 5000;
    const big = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      big[i * 3] = (i * 37) % 1000;
      big[i * 3 + 1] = (i * 91) % 700;
      big[i * 3 + 2] = 1;
    }
    const t0 = performance.now();
    for (let k = 0; k < 200; k++) pickNearest(big, n, 400 + k, 300, 10);
    expect((performance.now() - t0) / 200).toBeLessThan(2);
  });
});
