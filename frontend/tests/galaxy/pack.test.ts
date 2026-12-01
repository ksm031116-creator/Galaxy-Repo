import { describe, expect, it } from "vitest";
import { generateFakeGalaxy, FAKE_NOW } from "../../src/galaxy/core/fake";
import { allDots, commonAncestorKey, enclosingCircle, findNode, packCircles, packGalaxy, pathTo, viewBoxFor, type PackNode } from "../../src/galaxy/core/pack";
import { brightnessForAge, colorForIndex, PENDING_COLOR, recencyTier, sizeForTier } from "../../src/galaxy/core/palette";
import { classifiedIndices, frameTarget, pendingIndices } from "../../src/galaxy/core/framing";
import { readView, saveView } from "../../src/galaxy/core/viewPref";
import type { Galaxy } from "../../src/galaxy/core/types";

function lcg(seed: number) {
  let s = seed;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

describe("packCircles", () => {
  it("gives nothing for nothing and the origin for one circle", () => {
    expect(packCircles([])).toEqual([]);
    expect(packCircles([5])).toEqual([{ x: 0, y: 0 }]);
  });

  it("never overlaps, whatever the sizes, and is deterministic", () => {
    const rnd = lcg(7);
    const radii = Array.from({ length: 200 }, () => 0.5 + rnd() * 4);
    const a = packCircles(radii);
    const b = packCircles(radii);
    expect(a).toEqual(b);
    for (let i = 0; i < radii.length; i++) {
      for (let j = i + 1; j < radii.length; j++) {
        expect(Math.hypot(a[i].x - a[j].x, a[i].y - a[j].y)).toBeGreaterThanOrEqual(radii[i] + radii[j] - 1e-6);
      }
    }
  });

  it("puts the biggest circle at the centre", () => {
    const p = packCircles([1, 6, 2]);
    expect(p[1]).toEqual({ x: 0, y: 0 });
  });
});

describe("enclosingCircle", () => {
  it("contains every circle", () => {
    const circles = [
      { x: 0, y: 0, r: 3 },
      { x: 10, y: 2, r: 1 },
      { x: -4, y: -8, r: 2 },
    ];
    const e = enclosingCircle(circles);
    for (const c of circles) expect(Math.hypot(c.x - e.x, c.y - e.y) + c.r).toBeLessThanOrEqual(e.r + 1e-9);
  });
  it("handles zero and one circle", () => {
    expect(enclosingCircle([]).r).toBe(0);
    expect(enclosingCircle([{ x: 1, y: 2, r: 3 }])).toEqual({ x: 1, y: 2, r: 3 });
  });
});

function cats() {
  return [
    { id: 1, parent_id: null, name: "마케팅", color_index: 0, center: [0, 0, 0] as [number, number, number], document_count: 0, radius: 1, total_document_count: 0 },
    { id: 2, parent_id: 1, name: "브랜드", color_index: 1, center: [0, 0, 0] as [number, number, number], document_count: 0, radius: 1, total_document_count: 0 },
    { id: 3, parent_id: null, name: "과학", color_index: 2, center: [0, 0, 0] as [number, number, number], document_count: 0, radius: 1, total_document_count: 0 },
  ];
}
const star = (id: number, category_id: number, created_at: string, extra: Partial<Galaxy["stars"][number]> = {}) => ({
  document_id: id,
  title: `문서${id}`,
  category_id,
  position: [0, 0, 0] as [number, number, number],
  pending: false,
  status: "done",
  created_at,
  ...extra,
});
const NOW = Date.parse("2026-11-30T00:00:00Z");
const day = (n: number) => new Date(NOW - n * 86_400_000).toISOString();

function contains(parent: PackNode, child: PackNode) {
  return Math.hypot(child.x - parent.x, child.y - parent.y) + child.r <= parent.r + 1e-6;
}

describe("packGalaxy", () => {
  const galaxy: Galaxy = {
    layout_version: 1,
    categories: cats(),
    stars: [star(1, 2, day(1)), star(2, 2, day(100)), star(3, 1, day(40)), star(4, 3, day(500)), star(5, 3, day(2), { pending: true, status: "analyzing" }), star(6, 99, day(3))],
  };

  it("nests categories by parent_id and puts documents inside their own category", () => {
    const root = packGalaxy(galaxy, NOW);
    const marketing = findNode(root, "c1")!;
    const brand = findNode(root, "c2")!;
    expect(marketing.children.map((c) => c.key)).toContain("c2");
    expect(brand.children.map((c) => c.key).sort()).toEqual(["s1", "s2"]);
    expect(marketing.children.map((c) => c.key)).toContain("s3");
    expect(findNode(root, "c3")!.children.map((c) => c.key)).toEqual(["s4"]);
    expect(contains(marketing, brand)).toBe(true);
    expect(contains(brand, findNode(root, "s1")!)).toBe(true);
  });

  it("keeps every circle inside its parent and siblings apart", () => {
    const g = generateFakeGalaxy(400, { now: FAKE_NOW });
    const root = packGalaxy(g, FAKE_NOW);
    const check = (n: PackNode) => {
      for (const c of n.children) {
        expect(contains(n, c)).toBe(true);
        if (c.kind !== "star") check(c);
      }
      for (let i = 0; i < n.children.length; i++) {
        for (let j = i + 1; j < n.children.length; j++) {
          const a = n.children[i];
          const b = n.children[j];
          expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThanOrEqual(a.r + b.r - 1e-6);
        }
      }
    };
    check(root);
    expect(allDots(root)).toHaveLength(400);
  });

  it("is deterministic", () => {
    const g = generateFakeGalaxy(150, { now: FAKE_NOW });
    expect(JSON.stringify(packGalaxy(g, FAKE_NOW))).toBe(JSON.stringify(packGalaxy(g, FAKE_NOW)));
  });

  it("colours and sizes dots with the same recency rules as the 3D view", () => {
    const root = packGalaxy(galaxy, NOW);
    const young = findNode(root, "s1")!;
    const old = findNode(root, "s4")!;
    expect(young.star!.brightness).toBe(brightnessForAge(1 * 86_400_000));
    expect(old.star!.brightness).toBe(brightnessForAge(500 * 86_400_000));
    expect(young.r).toBeCloseTo(sizeForTier(recencyTier(1 * 86_400_000)) / 11);
    expect(young.r).toBeGreaterThan(old.r);
    expect(young.star!.color).toBe(colorForIndex(1));
    expect(old.star!.color).toBe(colorForIndex(2));
  });

  it("gathers pending stars and stars of unknown categories into a separate group", () => {
    const root = packGalaxy(galaxy, NOW);
    const pending = findNode(root, "pending")!;
    expect(pending.kind).toBe("pending");
    expect(pending.children.map((c) => c.key).sort()).toEqual(["s5", "s6"]);
    expect(pending.children.every((c) => c.star!.color === PENDING_COLOR && c.star!.pending)).toBe(true);
    // 분류된 카테고리 안에는 들어가지 않는다
    expect(findNode(root, "c3")!.children.map((c) => c.key)).not.toContain("s5");
  });

  it("copes with no stars, an empty category, and a category loop", () => {
    const empty = packGalaxy({ layout_version: 1, categories: [], stars: [] }, NOW);
    expect(empty.children).toEqual([]);
    const lonely = packGalaxy({ layout_version: 1, categories: cats(), stars: [] }, NOW);
    expect(findNode(lonely, "c3")!.r).toBeGreaterThan(0);
    const loop = packGalaxy(
      { layout_version: 1, categories: [{ ...cats()[0], id: 1, parent_id: 2 }, { ...cats()[1], id: 2, parent_id: 1 }], stars: [star(1, 1, day(1))] },
      NOW,
    );
    expect(allDots(loop)).toHaveLength(1);
  });

  it("packs a few thousand stars quickly", () => {
    const g = generateFakeGalaxy(3000, { now: FAKE_NOW });
    const t0 = performance.now();
    const root = packGalaxy(g, FAKE_NOW);
    expect(allDots(root)).toHaveLength(3000);
    // 느린 컴퓨터에서도 흔들리지 않도록 아주 넉넉한 한계만 둔다
    expect(performance.now() - t0).toBeLessThan(20_000);
  });
});

describe("view helpers", () => {
  it("builds a viewBox that fits the circle for wide and tall screens", () => {
    const wide = viewBoxFor({ x: 10, y: 20, r: 50 }, 2, 1);
    expect(wide).toEqual({ x: -40 - 50, y: -30, w: 200, h: 100 });
    const tall = viewBoxFor({ x: 0, y: 0, r: 50 }, 0.5, 1);
    expect(tall.w).toBe(100);
    expect(tall.h).toBe(200);
    expect(viewBoxFor({ x: 0, y: 0, r: 5 }, Number.NaN).w).toBe(viewBoxFor({ x: 0, y: 0, r: 5 }, 1).w);
  });

  it("finds paths and the common ancestor of matches", () => {
    const g: Galaxy = { layout_version: 1, categories: cats(), stars: [star(1, 2, day(1)), star(2, 2, day(2)), star(3, 1, day(3)), star(4, 3, day(4))] };
    const root = packGalaxy(g, NOW);
    expect(pathTo(root, "s1").map((n) => n.key)).toEqual(["root", "c1", "c2", "s1"]);
    expect(commonAncestorKey(root, ["s1", "s2"])).toBe("c2");
    expect(commonAncestorKey(root, ["s1", "s3"])).toBe("c1");
    expect(commonAncestorKey(root, ["s1", "s4"])).toBe("root");
    expect(commonAncestorKey(root, ["s4"])).toBe("c3");
    expect(commonAncestorKey(root, [])).toBe("root");
  });
});

describe("first-view framing ignores pending stars", () => {
  it("lists only classified stars, or everything when that is not meaningful", () => {
    expect(classifiedIndices(Uint8Array.from([0, 1, 0, 1]))).toEqual([0, 2]);
    expect(classifiedIndices(Uint8Array.from([0, 0]))).toBeUndefined();
    expect(classifiedIndices(Uint8Array.from([1, 1]))).toBeUndefined();
    expect(pendingIndices(Uint8Array.from([0, 1, 0, 1]))).toEqual([1, 3]);
  });

  it("keeps the camera close to the categories even with a ring of pending stars at radius 1000", () => {
    const g = generateFakeGalaxy(200, { now: FAKE_NOW });
    const pos = new Float32Array(g.stars.length * 3);
    const pend = new Uint8Array(g.stars.length);
    g.stars.forEach((s, i) => {
      pos.set(s.position, i * 3);
      pend[i] = s.pending ? 1 : 0;
    });
    expect(pend.some((v) => v === 1)).toBe(true);
    const opts = { fov: 50, aspect: 1.6, minDistance: 10 };
    const all = frameTarget(pos, undefined, opts);
    const classified = frameTarget(pos, classifiedIndices(pend), opts);
    // 먼 고리까지 넣으면 거리가 훨씬 멀어져 은하가 점처럼 보인다
    expect(all.distance).toBeGreaterThan(classified.distance * 3);
    expect(classified.distance).toBeLessThan(600);
  });
});

describe("remembered view", () => {
  const store = (initial: string | null) => {
    const data = new Map<string, string>(initial ? [["galaxy-view", initial]] : []);
    return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v) };
  };
  it("defaults to 3d, remembers 2d, and ignores junk", () => {
    expect(readView(store(null))).toBe("3d");
    expect(readView(store("2d"))).toBe("2d");
    expect(readView(store("zzz"))).toBe("3d");
    const s = store(null);
    saveView("2d", s);
    expect(readView(s)).toBe("2d");
  });
  it("survives storage that throws", () => {
    const bad = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    };
    expect(readView(bad)).toBe("3d");
    expect(() => saveView("2d", bad)).not.toThrow();
    expect(readView(null)).toBe("3d");
  });
});
