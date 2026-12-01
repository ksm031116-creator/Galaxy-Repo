// Yggdrasil Diff 첫 화면: 카테고리를 가지로 나눈 "예쁜 나무 한 그루"의 자리 계산(순수 계산, DOM 없음).
// 소유자가 승인한 예상 그림(캔버스 680×620)의 계산을 그대로 옮기고, 실제 자료(카테고리 수·변경 수)와 칸 크기에 맞게 일반화했다.
// 큰 가지 = 맨 위 카테고리, 구슬 = 바로 아래 카테고리, 구슬 둘레의 작은 가지 = 그 아래(손자) 카테고리. 실제 변경은 그리지 않는다.
import type { YggOverviewCategory } from "../../shared/api/types";

export type P = [number, number];
export type RGB = [number, number, number];

/** 3차 베지어 가지 하나. top 은 맨 위 카테고리 번호(tops 의 순서), -1 은 줄기·뿌리처럼 여럿이 함께 쓰는 것 */
export interface Limb {
  A: P;
  B: P;
  P1: P;
  P2: P;
  w0: number;
  w1: number;
  top: number;
  leaf: boolean;
  len: number;
  /** 줄기: 아래가 넓게 퍼진다 */
  flare?: boolean;
}
export interface Twig { p: P; c: P; e: P; w: number; top: number; a: number }
export interface Mini { p: P; c: P; e: P; top: number; orb: number }
export interface Dot { x: number; y: number; r: number; a: number; top: number }
export interface Star { x: number; y: number; r: number; a: number }

export interface OverviewTop {
  id: number;
  name: string;
  commits: number;
  color: RGB;
  /** 변경이 많을수록 밝게(0.6~1) */
  glow: number;
  bough: Limb | null;
  /** 확대할 때 향하는 곳(그 가지의 구슬들 가운데) */
  focus: P;
}

export interface Orb {
  id: number;
  topId: number;
  top: number;
  name: string;
  commits: number;
  x: number;
  y: number;
  r: number;
  th: number;
  kids: number;
}

export interface OverviewLabel {
  id: number;
  kind: "top" | "orb";
  top: number;
  text: string;
  /** 변경 수(천 단위 쉼표) */
  count: string;
  nameW: number;
  font: number;
  x: number;
  y: number;
  w: number;
  h: number;
  /** 자리가 없어 평소에는 안 보인다(마우스를 올리면 보인다) */
  hidden: boolean;
  /** 이름표가 가리키는 점(구슬이면 그 반지름) */
  anchor: { x: number; y: number; r: number };
}

export interface OverviewLayout {
  width: number;
  height: number;
  O: P;
  T: P;
  BASE: P;
  trunk: Limb;
  limbs: Limb[];
  roots: Limb[];
  twigs: Twig[];
  minis: Mini[];
  dots: Dot[];
  stars: Star[];
  tops: OverviewTop[];
  orbs: Orb[];
  labels: OverviewLabel[];
}

/** 글자 폭 재기(px). 없으면 글자 수로 어림한다(한글·한자는 넓게). */
export type MeasureText = (text: string, px: number) => number;
export const estimateText: MeasureText = (text, px) => {
  let w = 0;
  for (const ch of text) w += (ch.codePointAt(0) ?? 0) > 0x2e80 ? px * 0.95 : px * 0.56;
  return w;
};

/** 얼음빛 계열 8색(그림의 청록·연보라 포함). 맨 위 카테고리의 color_index 로 돌려 쓴다. */
export const ICE_COLORS: RGB[] = [
  [110, 236, 255], // 청록
  [168, 178, 255], // 연보라
  [128, 248, 210], // 민트
  [140, 196, 255], // 하늘
  [204, 168, 255], // 라벤더
  [96, 224, 228], // 아쿠아
  [186, 226, 255], // 얼음
  [150, 255, 236], // 물빛 민트
];
const NEUTRAL: RGB = [200, 240, 255];

export const BH = 620;
const MIN_W = 680;
const MAX_W = 1100;
const D = Math.PI / 180;
const FAN = 72 * D;
const MAX_KIDS = 9;

export function colorOf(L: OverviewLayout, top: number): RGB {
  return top < 0 ? NEUTRAL : L.tops[top].color;
}

export function cub(l: Pick<Limb, "A" | "B" | "P1" | "P2">, t: number): P {
  const u = 1 - t;
  return [
    u * u * u * l.A[0] + 3 * u * u * t * l.P1[0] + 3 * u * t * t * l.P2[0] + t * t * t * l.B[0],
    u * u * u * l.A[1] + 3 * u * u * t * l.P1[1] + 3 * u * t * t * l.P2[1] + t * t * t * l.B[1],
  ];
}

function tan(l: Limb, t: number): P {
  const u = 1 - t;
  const x = 3 * u * u * (l.P1[0] - l.A[0]) + 6 * u * t * (l.P2[0] - l.P1[0]) + 3 * t * t * (l.B[0] - l.P2[0]);
  const y = 3 * u * u * (l.P1[1] - l.A[1]) + 6 * u * t * (l.P2[1] - l.P1[1]) + 3 * t * t * (l.B[1] - l.P2[1]);
  const n = Math.hypot(x, y) || 1;
  return [x / n, y / n];
}

/** 아래로 처지지 않게 돌린 방향 */
function rot(v: P, al: number): P {
  const cs = Math.cos(al);
  let sn = Math.sin(al);
  let d: P = [v[0] * cs - v[1] * sn, v[0] * sn + v[1] * cs];
  if (d[1] > 0.05) {
    sn = -sn;
    d = [v[0] * cs - v[1] * sn, v[0] * sn + v[1] * cs];
  }
  if (d[1] > 0.05) d = [d[0], -Math.abs(d[1]) * 0.4];
  return d;
}

interface Leaf {
  top: number;
  th: number;
  x: number;
  y: number;
  ghost: boolean;
  wt: number;
  cat: YggOverviewCategory | null;
  kids: number;
  limb?: Limb;
}

const fmt = (n: number) => Math.max(0, Math.round(n)).toLocaleString("en-US");

/**
 * 칸 크기에 맞춘 계산 좌표의 폭(680~1100). step 을 주면 그 단위로 반올림한다(창 크기를 끄는 동안 다시 계산을 줄인다).
 * 배치는 이 폭에만 달려 있으므로, 같은 폭이면 그림도 같다.
 */
export function overviewWidth(box: { width: number; height: number }, step = 1): number {
  const ratio = box.width > 0 && box.height > 0 ? box.width / box.height : MIN_W / BH;
  return Math.max(MIN_W, Math.min(MAX_W, Math.round((BH * ratio) / step) * step));
}

/**
 * 카테고리 목록(아래 카테고리까지 합친 documents·commits)과 칸 크기로 나무의 모든 자리를 계산한다.
 * 같은 입력이면 항상 같은 결과다(씨앗 난수). 좌표는 높이 620 고정, 폭은 칸 비율에 맞춘 680~1100 의 계산 좌표계다.
 */
export function layoutOverview(categories: YggOverviewCategory[], box: { width: number; height: number }, measure: MeasureText = estimateText): OverviewLayout {
  let seed = 20261201;
  const R = () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const rr = (a: number, b: number) => a + (b - a) * R();
  const safeMeasure: MeasureText = (t, px) => {
    const w = measure(t, px);
    return Number.isFinite(w) && w > 0 ? w : estimateText(t, px);
  };

  const BW = overviewWidth(box);
  const sx = BW / MIN_W;
  const cx = BW / 2;
  const O: P = [cx, 396];
  const T: P = [cx - 3, 392];
  const BASE: P = [cx, 524];
  const EA = 236 * sx;
  const EB = 300;
  const rad = (t: number) => 1 / Math.sqrt(Math.pow(Math.sin(t) / EA, 2) + Math.pow(Math.cos(t) / EB, 2));

  // ---- 자료 → 맨 위 카테고리와 구슬 ----
  const live = categories.filter((c) => c.documents > 0);
  const byId = [...live].sort((a, b) => a.id - b.id);
  // 부모가 목록에 없으면(지워진 부모 등) 맨 위로 취급한다
  const liveIds = new Set(byId.map((c) => c.id));
  const topCats = byId.filter((c) => c.parent_id === null || !liveIds.has(c.parent_id));
  const kidsOf = (id: number) => byId.filter((c) => c.parent_id === id);
  const maxC = Math.max(1, ...topCats.map((c) => c.commits));
  const tops: OverviewTop[] = topCats.map((c) => ({
    id: c.id,
    name: c.name,
    commits: c.commits,
    color: ICE_COLORS[((c.color_index % 8) + 8) % 8],
    glow: 0.6 + 0.4 * (Math.log10(c.commits + 1) / Math.log10(maxC + 1)),
    bough: null,
    focus: [cx, 250],
  }));
  const subsOf = topCats.map((c) => {
    const subs = kidsOf(c.id);
    return (subs.length ? subs : [c]).map((s) => ({ cat: s, kids: s === c ? 0 : Math.min(MAX_KIDS, kidsOf(s.id).length) }));
  });
  const totalOrbs = subsOf.reduce((n, s) => n + s.length, 0);
  // 구슬이 많으면 구슬과 글자를 조금 줄인다
  let orbScale = totalOrbs > 24 ? Math.max(0.6, Math.sqrt(24 / totalOrbs)) : 1;
  const orbFont = totalOrbs > 24 ? 10 : 11;
  const orbBase = (c: number) => 3 + 1.5 * Math.log10(c + 1);

  // ---- 끝(구슬과 장식 가지)의 자리 ----
  const leaves: Leaf[] = [];
  const tot = subsOf.reduce((s, x) => s + Math.sqrt(x.length) + 2, 0);
  let a0 = -FAN;
  subsOf.forEach((subs, ti) => {
    const span = (2 * FAN * (Math.sqrt(subs.length) + 2)) / tot;
    const lo = a0 + Math.min(1.2 * D, span / 4);
    const hi = a0 + span - Math.min(1.2 * D, span / 4);
    const cl = (t: number) => Math.max(lo, Math.min(hi, t));
    const pt = (th: number, r: number, o: Omit<Leaf, "top" | "th" | "x" | "y">): Leaf => ({ top: ti, th, x: O[0] + r * Math.sin(th), y: O[1] - r * Math.cos(th), ...o });
    const s = subs.slice().sort((p, q) => q.cat.commits - p.cat.commits || p.cat.id - q.cat.id);
    const ord: typeof subs = [];
    s.forEach((x, i) => (i % 2 ? ord.push(x) : ord.unshift(x)));
    const M = ord.length;
    const S = Math.max(M, Math.round(span / (8.5 * D)));
    const slot: (typeof subs[number] | null)[] = new Array(S).fill(null);
    ord.forEach((x, j) => (slot[Math.min(S - 1, Math.floor(((j + 0.5) * S) / M))] = x));
    // 구슬이 촘촘하면 고리를 늘려(1.0, 0.85, 0.7, 0.55) 번갈아 놓는다
    const gap = (rad((a0 + span / 2)) * span) / S;
    const rings = Math.max(2, Math.min(4, Math.ceil((26 * orbScale) / Math.max(1, gap))));
    const tiers = Array.from({ length: rings }, (_, i) => 1 - 0.15 * i);
    let ri = 0;
    let gi = 0;
    for (let i = 0; i < S; i++) {
      const x = slot[i];
      const th = cl(lo + ((i + 0.5) / S) * (hi - lo) + rr(-1, 1) * Math.min(D, (0.3 * (hi - lo)) / S)); // 촘촘하면 흔들림도 줄인다
      const tier = x ? tiers[ri++ % rings] : [0.68, 0.92, 0.78][gi++ % 3];
      const r = rad(th) * (tier + rr(-0.025, 0.025));
      leaves.push(pt(th, r, { ghost: !x, wt: x ? 1 + Math.log10(x.cat.commits + 1) : 0.9, cat: x ? x.cat : null, kids: x ? x.kids : 0 }));
    }
    const inner = Math.round(span / (15 * D));
    for (let i = 0; i < inner; i++) {
      const th = cl(lo + ((i + 0.5) / inner) * (hi - lo) + rr(-3, 3) * D);
      leaves.push(pt(th, rad(th) * rr(0.46, 0.6), { ghost: true, wt: 0.7, cat: null, kids: 0 }));
    }
    a0 += span;
  });
  leaves.sort((a, b) => a.th - b.th);

  // ---- 가지: 각도 순으로 묶어 둘로 나누기를 되풀이 ----
  const limbs: Limb[] = [];
  const boughs: (Limb | undefined)[] = [];
  const WT = leaves.reduce((s, l) => s + l.wt, 0);
  const q = Math.min(1, 55 / Math.max(1, WT)); // 구슬이 아주 많아도 줄기 꼭대기가 밑동보다 굵어지지 않게
  const wOf = (w: number) => 0.8 + 1.45 * Math.pow(w * q, 0.6);
  function limb(A: P, inD: P, B: P, w0: number, w1: number, top: number, leaf: boolean) {
    const dx = B[0] - A[0];
    const dy = B[1] - A[1];
    const len = Math.hypot(dx, dy) || 1;
    const d = [dx / len, dy / len];
    let o: P = leaf ? [d[0] * 0.7, d[1] * 0.7 - 0.55] : [d[0] * 0.9, d[1] * 0.9 - 0.3];
    const ol = Math.hypot(o[0], o[1]);
    o = [o[0] / ol, o[1] / ol];
    const l: Limb = { A, B, P1: [A[0] + inD[0] * len * 0.36, A[1] + inD[1] * len * 0.36], P2: [B[0] - o[0] * len * 0.3, B[1] - o[1] * len * 0.3], w0, w1, top, leaf, len };
    limbs.push(l);
    return { o, l };
  }
  function grow(A: P, inD: P, L: Leaf[], depth: number) {
    const n = L.length;
    const W = L.reduce((s, l) => s + l.wt, 0);
    const topSet = new Set(L.map((l) => l.top));
    const top = topSet.size === 1 ? L[0].top : -1;
    if (n === 1) {
      const need = 8 + 0.1 * Math.abs(L[0].x - A[0]);
      if (A[1] - L[0].y < need) L[0].y = A[1] - need;
      const r = limb(A, inD, [L[0].x, L[0].y], wOf(W), 1.1, top, true);
      L[0].limb = r.l;
      if (!boughs[top]) boughs[top] = r.l;
      return;
    }
    let kk = 1;
    if (topSet.size > 1) {
      let best = 1e9;
      for (let i = 1; i < n; i++)
        if (L[i - 1].top !== L[i].top) {
          const sc = Math.abs(i - n / 2);
          if (sc < best) {
            best = sc;
            kk = i;
          }
        }
    } else if (n > 3) kk = Math.max(1, Math.min(n - 1, Math.round(n * (depth % 2 ? 0.6 : 0.4))));
    else if (n === 3) kk = depth % 2 ? 2 : 1;
    let cxw = 0;
    let cyw = 0;
    L.forEach((l) => {
      cxw += l.x * l.wt;
      cyw += l.y * l.wt;
    });
    cxw /= W;
    cyw /= W;
    const f = topSet.size > 1 ? 0.24 : n >= 6 ? 0.36 : n >= 3 ? 0.42 : 0.5;
    const F: P = [A[0] + (cxw - A[0]) * f, A[1] + (cyw - A[1]) * f];
    F[1] = Math.min(F[1], A[1] - 6 - 0.1 * Math.abs(F[0] - A[0]));
    const Wa = L.slice(0, kk).reduce((s, l) => s + l.wt, 0);
    const r = limb(A, inD, F, wOf(W), wOf(Math.max(Wa, W - Wa)), top, false);
    if (top >= 0 && !boughs[top]) boughs[top] = r.l;
    grow(F, r.o, L.slice(0, kk), depth + 1);
    grow(F, r.o, L.slice(kk), depth + 1);
  }
  if (leaves.length) grow(T, [-0.02, -1], leaves, 0);
  // 가지가 처지지 않게 끝을 올리다(need) 구슬 둘이 거의 포개지면, 위쪽 구슬을 가지째 조금 더 올린다(위로만 움직인다)
  const realLeaves = leaves.filter((l) => !l.ghost);
  for (let pass = 0, moved = true; moved && pass < 12; pass++) {
    moved = false;
    for (let i = 0; i < realLeaves.length; i++)
      for (let j = i + 1; j < realLeaves.length; j++) {
        const a = realLeaves[i];
        const b = realLeaves[j];
        const need = (orbBase(a.cat!.commits) + orbBase(b.cat!.commits)) * Math.min(orbScale, 0.7) + 1;
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d >= need) continue;
        const u = a.y < b.y || (a.y === b.y && a.x < b.x) ? a : b;
        const o = u === a ? b : a;
        const dx = u.x - o.x;
        const dy = -Math.sqrt(Math.max(0, need * need - dx * dx)) - (u.y - o.y) - 0.5; // 위로 올려 거리를 need 로
        u.y += dy;
        for (const p of [u.limb!.B, u.limb!.P2]) p[1] += dy;
        moved = true;
      }
  }

  // ---- 잔가지와 빛점 ----
  const twigs: Twig[] = [];
  const dots: Dot[] = [];
  function twig(p: P, dir: P, len: number, depth: number, top: number) {
    const up = [dir[0] * 0.8, dir[1] * 0.8 - 0.35];
    const n = Math.hypot(up[0], up[1]);
    const e: P = [p[0] + (up[0] / n) * len, p[1] + (up[1] / n) * len];
    const c: P = [p[0] + dir[0] * len * 0.5, p[1] + dir[1] * len * 0.5];
    twigs.push({ p, c, e, w: depth === 0 ? 1.1 : 0.7, top, a: depth === 0 ? 0.5 : 0.36 });
    dots.push({ x: e[0], y: e[1], r: rr(0.7, 1.5), a: rr(0.45, 0.95), top });
    if (depth < 2 && len > 9) {
      const m = depth === 0 ? 2 : 1;
      for (let i = 0; i < m; i++) {
        const t = rr(0.35, 0.8);
        const u = 1 - t;
        const qq: P = [u * u * p[0] + 2 * u * t * c[0] + t * t * e[0], u * u * p[1] + 2 * u * t * c[1] + t * t * e[1]];
        const tg = [2 * u * (c[0] - p[0]) + 2 * t * (e[0] - c[0]), 2 * u * (c[1] - p[1]) + 2 * t * (e[1] - c[1])];
        const tl = Math.hypot(tg[0], tg[1]) || 1;
        const al = rr(28, 55) * D * (R() < 0.5 ? 1 : -1);
        twig(qq, rot([tg[0] / tl, tg[1] / tl], al), len * rr(0.45, 0.62), depth + 1, top);
      }
    }
  }
  limbs.forEach((l) => {
    const cnt = Math.max(1, Math.round(l.len / (l.leaf ? 17 : 22)));
    for (let i = 0; i < cnt; i++) {
      const t = l.leaf ? rr(0.25, 0.95) : rr(0.3, 0.98);
      const al = rr(30, 62) * D * (i % 2 ? 1 : -1);
      twig(cub(l, t), rot(tan(l, t), al), rr(14, 30) * (l.leaf ? 1 : 1.15), 0, l.top);
    }
  });
  const minis: Mini[] = [];
  leaves.forEach((l) => {
    const tg = tan(l.limb!, 1);
    if (l.ghost) {
      const m = 5 + Math.floor(R() * 3);
      for (let i = 0; i < m; i++) {
        const al = ((i + 0.5) / m - 0.5) * 140 * D + rr(-10, 10) * D;
        twig([l.x, l.y], rot(tg, al), rr(13, 26), 1, l.top);
      }
    }
    for (let i = 0; i < l.kids; i++) {
      const al = ((i + 0.5) / l.kids - 0.5) * 150 * D + rr(-8, 8) * D;
      const d = rot(tg, al);
      const len = rr(24, 40);
      const e: P = [l.x + d[0] * len, l.y + d[1] * len - len * 0.18];
      minis.push({ p: [l.x, l.y], c: [l.x + d[0] * len * 0.55, l.y + d[1] * len * 0.55], e, top: l.top, orb: l.cat!.id });
      twig(e, [d[0], d[1] - 0.2], rr(9, 15), 1, l.top);
    }
    const m = l.ghost ? 9 : 13;
    for (let i = 0; i < m; i++) {
      const a = rr(0, 6.283);
      const r = Math.sqrt(R()) * 30;
      dots.push({ x: l.x + Math.cos(a) * r, y: l.y + Math.sin(a) * r * 0.8 - 6, r: rr(0.5, 1.3), a: rr(0.3, 0.8), top: l.top });
    }
  });

  // ---- 뿌리 ----
  const roots: Limb[] = [];
  [4, 26, 58, 88, 118, 150, 176, -10, 190].forEach((deg, i) => {
    const ph = deg * D;
    const len = rr(70, 120) + (i % 3) * 22;
    const c0 = Math.cos(ph);
    const sy = Math.sin(ph);
    const A: P = [BASE[0] + c0 * 7, BASE[1] - rr(12, 20)];
    const B: P = [BASE[0] + c0 * len, BASE[1] + 12 + sy * len * 0.3];
    const mx = BASE[0] + c0 * len * 0.5;
    const my = BASE[1] + 10 + sy * len * 0.15;
    const wig = rr(-9, 9);
    const r: Limb = { A, P1: [A[0] + c0 * 10, BASE[1] + 7 + sy * 4], P2: [mx - sy * wig, my + c0 * wig * 0.4 + rr(-3, 3)], B, w0: rr(7, 10), w1: 0.6, top: -1, leaf: false, len };
    roots.push(r);
    const qq = cub(r, rr(0.5, 0.68));
    const tg = tan(r, 0.6);
    const sd = i % 2 ? 1 : -1;
    const ln = len * rr(0.25, 0.4);
    const e: P = [qq[0] + (tg[0] * 0.85 - tg[1] * 0.5 * sd) * ln, qq[1] + (tg[1] * 0.85 + tg[0] * 0.5 * sd) * ln * 0.5 + 2];
    roots.push({ A: qq, P1: [qq[0] + tg[0] * ln * 0.3, qq[1] + tg[1] * ln * 0.3], P2: [(qq[0] + e[0]) / 2, (qq[1] + e[1]) / 2 + 1], B: e, w0: 2.2, w1: 0.5, top: -1, leaf: false, len: ln });
  });
  const trunk: Limb = { A: [BASE[0], BASE[1] - 4], P1: [cx + 7, 482], P2: [cx - 10, 438], B: T, w0: 24, w1: wOf(WT), top: -1, leaf: false, len: 132, flare: true };

  // ---- 별 ----
  const stars: Star[] = [];
  for (let i = 0; i < Math.round(150 * sx); i++) stars.push({ x: rr(0, BW), y: rr(0, BH * 0.8), r: rr(0.3, 1), a: rr(0.08, 0.4) });

  // ---- 구슬: 겹치면 모두 조금씩 줄인다 ----
  const real = leaves.filter((l) => !l.ghost);
  for (let i = 0; i < real.length; i++)
    for (let j = i + 1; j < real.length; j++) {
      const a = real[i];
      const b = real[j];
      const need = orbBase(a.cat!.commits) + orbBase(b.cat!.commits);
      const f = (Math.hypot(a.x - b.x, a.y - b.y) - 0.5) / need;
      if (f < orbScale) orbScale = Math.max(0.05, f * 0.98);
    }
  const orbs: Orb[] = real.map((l) => ({
    id: l.cat!.id,
    topId: tops[l.top].id,
    top: l.top,
    name: l.cat!.name,
    commits: l.cat!.commits,
    x: l.x,
    y: l.y,
    r: orbBase(l.cat!.commits) * orbScale,
    th: l.th,
    kids: l.kids,
  }));
  tops.forEach((t, ti) => {
    t.bough = boughs[ti] ?? null;
    const mine = orbs.filter((o) => o.top === ti);
    if (mine.length) t.focus = [mine.reduce((s, o) => s + o.x, 0) / mine.length, mine.reduce((s, o) => s + o.y, 0) / mine.length];
  });

  // ---- 이름표: 큰 가지 먼저(수가 큰 것부터), 그다음 구슬(수가 큰 것부터). 못 놓으면 숨긴다 ----
  const placed: OverviewLabel[] = [];
  const fits = (a: OverviewLabel, orbsToo: boolean) => {
    if (a.x < 6 || a.y < 6 || a.x + a.w > BW - 6 || a.y + a.h > BH - 6) return false;
    for (const b of placed) if (a.x < b.x + b.w + 3 && b.x < a.x + a.w + 3 && a.y < b.y + b.h + 3 && b.y < a.y + a.h + 3) return false;
    if (orbsToo)
      for (const o of orbs) {
        if (a.kind === "orb" && o.id === a.id) continue;
        const nx = Math.max(a.x, Math.min(o.x, a.x + a.w));
        const ny = Math.max(a.y, Math.min(o.y, a.y + a.h));
        if (Math.hypot(o.x - nx, o.y - ny) < o.r + 3) return false;
      }
    return true;
  };
  const tryPlace = (a: OverviewLabel, cand: P[]) => {
    for (const strict of [true, false]) {
      if (!strict && a.kind === "orb") break;
      for (const c of cand) {
        const t = { ...a, x: c[0], y: c[1] };
        if (fits(t, strict)) {
          a.x = c[0];
          a.y = c[1];
          a.hidden = false;
          placed.push(a);
          return;
        }
      }
    }
  };
  const labels: OverviewLabel[] = [];
  const clampX = (x: number, w: number) => Math.max(6, Math.min(BW - w - 6, x));
  tops
    .map((t, ti) => ({ t, ti }))
    .sort((a, b) => b.t.commits - a.t.commits || a.ti - b.ti)
    .forEach(({ t, ti }) => {
      const b = t.bough;
      // 맨 위가 둘 이하면 그림대로 큰 가지 위(0.42). 셋 이상이면 큰 가지가 줄기 가까이에서 갈라져 이름표가 한데 몰리므로
      // 그 가지의 구슬들 쪽으로 절반쯤 내보내 어느 가지의 이름인지 보이게 한다
      const p: P = !b ? t.focus : tops.length <= 2 ? cub(b, 0.42) : [b.A[0] + (t.focus[0] - b.A[0]) * 0.5, b.A[1] + (t.focus[1] - b.A[1]) * 0.5];
      const side = p[0] < T[0] ? -1 : 1;
      const name = t.name.length > 16 ? `${t.name.slice(0, 15)}…` : t.name;
      const count = fmt(t.commits);
      const nameW = safeMeasure(name, 13);
      const w = nameW + safeMeasure(count, 11) + 25;
      const h = 24;
      const bx = (s: number) => clampX(p[0] + s * 24 - (s < 0 ? w : 0), w);
      const a: OverviewLabel = { id: t.id, kind: "top", top: ti, text: name, count, nameW, font: 13, w, h, x: bx(side), y: Math.max(6, Math.min(BH - h - 6, p[1] + 12)), hidden: true, anchor: { x: p[0], y: p[1], r: 0 } };
      const cand: P[] = [];
      for (const dy of [12, -h - 12, 40, -h - 40, 70, -h - 70]) for (const s of [side, -side]) cand.push([bx(s), p[1] + dy]);
      tryPlace(a, cand);
      labels.push(a);
    });
  orbs
    .slice()
    .sort((a, b) => b.commits - a.commits || a.id - b.id)
    .forEach((o) => {
      const name = o.name.length > 11 ? `${o.name.slice(0, 10)}…` : o.name;
      const count = fmt(o.commits);
      const nameW = safeMeasure(name, orbFont);
      const w = nameW + safeMeasure(count, 11) + 19;
      const h = 18;
      const ro = o.r;
      const out = o.x < cx ? -1 : 1;
      const sideAt = (s: number): P => [s < 0 ? o.x - ro - 7 - w : o.x + ro + 7, o.y - h / 2];
      const up: P = [o.x - w / 2, o.y - ro - 7 - h];
      const dn: P = [o.x - w / 2, o.y + ro + 7];
      const so = sideAt(out);
      const si = sideAt(-out);
      const cand: P[] = (Math.abs(o.th) < 24 * D ? [up, so, si, dn] : [so, up, dn, si]).concat([
        [so[0], so[1] - 15],
        [so[0], so[1] + 15],
        [up[0] + out * 30, up[1] - 8],
        [up[0] - out * 30, up[1] - 8],
        [so[0] + out * 14, so[1] - 30],
        [so[0] + out * 14, so[1] + 30],
        [si[0], si[1] - 15],
        [si[0], si[1] + 15],
        [dn[0] + out * 30, dn[1] + 8],
      ]);
      const a: OverviewLabel = {
        id: o.id,
        kind: "orb",
        top: o.top,
        text: name,
        count,
        nameW,
        font: orbFont,
        w,
        h,
        x: clampX(cand[0][0], w),
        y: Math.max(6, Math.min(BH - h - 6, cand[0][1])),
        hidden: true,
        anchor: { x: o.x, y: o.y, r: o.r },
      };
      // 맨 위 카테고리가 스스로 구슬이면 이름표는 큰 가지 이름표 하나로 충분하다
      if (o.id !== o.topId) tryPlace(a, cand);
      labels.push(a);
    });

  return { width: BW, height: BH, O, T, BASE, trunk, limbs, roots, twigs, minis, dots, stars, tops, orbs, labels };
}

/**
 * 첫 화면에서 맨 위 카테고리마다 그 큰 가지가 뻗는 쪽: 그 가지가 차지하는 각도 칸의 가운데(위쪽 0, 오른쪽 +, 라디안).
 * layoutOverview 의 칸 나누기와 같은 계산이고 카테고리 구조로만 정해진다(칸 크기·변경 수에 기대지 않는다). 가지 화면이 방향을 이어받는 데 쓴다.
 */
export function topAngles(categories: YggOverviewCategory[]): Map<number, number> {
  const byId = categories.filter((c) => c.documents > 0).sort((a, b) => a.id - b.id);
  const liveIds = new Set(byId.map((c) => c.id));
  const topCats = byId.filter((c) => c.parent_id === null || !liveIds.has(c.parent_id));
  const sizes = topCats.map((c) => Math.max(1, byId.filter((k) => k.parent_id === c.id).length));
  const tot = sizes.reduce((s, n) => s + Math.sqrt(n) + 2, 0);
  const out = new Map<number, number>();
  let a0 = -FAN;
  topCats.forEach((c, i) => {
    const span = (2 * FAN * (Math.sqrt(sizes[i]) + 2)) / tot;
    out.set(c.id, a0 + span / 2);
    a0 += span;
  });
  return out;
}

/** 계산 좌표의 한 점에서 가리키는 카테고리 이름표(보이는 이름표 → 구슬 → 큰 가지 순) */
export function hitOverview(L: OverviewLayout, x: number, y: number): OverviewLabel | null {
  for (const a of L.labels) if (!a.hidden && x >= a.x && x <= a.x + a.w && y >= a.y && y <= a.y + a.h) return a;
  let best: { a: OverviewLabel; d: number } | null = null;
  for (const o of L.orbs) {
    const d = Math.hypot(x - o.x, y - o.y);
    const a = L.labels.find((l) => l.kind === "orb" && l.id === o.id);
    if (a && d < Math.max(12, o.r + 6) && (!best || d < best.d)) best = { a, d };
  }
  if (best) return best.a;
  for (const l of L.limbs) {
    if (l.top < 0) continue;
    for (let i = 0; i <= 12; i++) {
      const p = cub(l, i / 12);
      if (Math.hypot(x - p[0], y - p[1]) < Math.max(6, (l.w0 + l.w1) / 4 + 3)) return L.labels.find((a) => a.kind === "top" && a.top === l.top) ?? null;
    }
  }
  return null;
}
