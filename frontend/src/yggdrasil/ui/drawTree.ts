// 가지 화면을 2D 캔버스로 그린다. 질감은 첫 화면(drawOverview)과 같다: 빛 번짐 세 겹 + 몸통색 + 밝은 속심(0.42),
// 끝으로 갈수록 가늘어지는 굵기, 살짝 굽은 선, 가늘고 흐린 장식 잔가지와 빛점, 구슬의 빛무리, 이름표 알약. 바탕은 같은 어두운 공간과 별.
import { hash01, type BranchLabel, type BranchLayout, type LaidBranch, type Pt } from "../core/layout";
import { nodeScreenPx, nodeStyle, NODE_COLORS, type NodeKind } from "../core/nodeStyle";
import type { RGB } from "../core/overviewTree";
import { toScreen, type View } from "../core/view";

export interface DrawState {
  /** 선택된 자료(없으면 null). 있으면 그 가지만 밝고 나머지는 40% */
  selectedDoc: number | null;
  selectedCommit: string | null;
  /** 가지 색(첫 화면에서 이 가지가 받은 얼음빛 색) */
  tint: RGB;
  /** 마우스를 올리거나 키보드로 고른 곁가지 */
  hotCategory: number | null;
  font: string;
}

type Ctx = CanvasRenderingContext2D;

const sprites = new Map<string, HTMLCanvasElement>();

/** 마디 하나의 빛 무늬(64px). 모양: 원 / 마름모 / 고리 */
function sprite(kind: NodeKind): HTMLCanvasElement | null {
  const hit = sprites.get(kind);
  if (hit) return hit;
  if (typeof document === "undefined") return null;
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d");
  if (!g) return null;
  const color = NODE_COLORS[kind];
  const glow = g.createRadialGradient(32, 32, 2, 32, 32, 32);
  glow.addColorStop(0, `${color}cc`);
  glow.addColorStop(0.35, `${color}44`);
  glow.addColorStop(1, `${color}00`);
  g.fillStyle = glow;
  g.fillRect(0, 0, 64, 64);
  g.fillStyle = color;
  g.strokeStyle = color;
  if (kind === "person") {
    g.beginPath();
    g.arc(32, 32, 9, 0, Math.PI * 2);
    g.fill();
  } else if (kind === "ai") {
    g.beginPath();
    g.moveTo(32, 20);
    g.lineTo(44, 32);
    g.lineTo(32, 44);
    g.lineTo(20, 32);
    g.closePath();
    g.fill();
  } else {
    g.lineWidth = 4;
    g.beginPath();
    g.arc(32, 32, 9, 0, Math.PI * 2);
    g.stroke();
  }
  sprites.set(kind, c);
  return c;
}

/** 배율이 이보다 작으면(전체 보기 등) 빛 무늬 대신 또렷한 점으로 마디를 그린다. 빛 번짐끼리 붙어 마디가 뭉개 보이지 않게 한다. */
export const CRISP_BELOW = 0.6;

function drawCrispNodes(g: Ctx, branches: LaidBranch[], k: number, selectedDoc: number | null, minR: number) {
  const groups: Array<{ alpha: number; list: LaidBranch[] }> =
    selectedDoc === null
      ? [{ alpha: 1, list: branches }]
      : [
          { alpha: 0.4, list: branches.filter((b) => b.documentId !== selectedDoc) },
          { alpha: 1, list: branches.filter((b) => b.documentId === selectedDoc) },
        ];
  for (const { alpha, list } of groups) {
    g.globalAlpha = alpha;
    for (const kind of ["person", "ai", "restore"] as const) {
      g.beginPath();
      for (const b of list)
        for (const n of b.nodes) {
          const st = nodeStyle(n.commit);
          if (st.kind !== kind) continue;
          const r = Math.max(minR, nodeScreenPx(st.size * (b.small ? 0.8 : 1), k) / 2) / k;
          if (kind === "ai") {
            g.moveTo(n.x, n.y - r * 1.2);
            g.lineTo(n.x + r * 1.2, n.y);
            g.lineTo(n.x, n.y + r * 1.2);
            g.lineTo(n.x - r * 1.2, n.y);
            g.closePath();
          } else {
            g.moveTo(n.x + r, n.y);
            g.arc(n.x, n.y, r, 0, Math.PI * 2);
          }
        }
      if (kind === "restore") {
        g.strokeStyle = NODE_COLORS.restore;
        g.lineWidth = 1.2 / k;
        g.stroke();
      } else {
        g.fillStyle = NODE_COLORS[kind];
        g.fill();
      }
    }
  }
  g.globalAlpha = 1;
}

/** 노드를 화면에서 거의 일정한 크기로 보이게 하는 세계 단위 크기 */
export function nodeWorldSize(size: number, k: number): number {
  return (size * Math.max(0.6, Math.min(1.8, Math.sqrt(k)))) / k;
}

/** 꺾은선을 부드럽게(모서리 깎기 두 번). 굵기도 함께 나눈다. 끝점은 그대로 */
function smooth(pts: Pt[], ws: number[]): { p: Pt[]; w: number[] } {
  let p = pts;
  let w = ws;
  for (let it = 0; it < 2 && p.length > 2; it++) {
    const np: Pt[] = [p[0]];
    const nw: number[] = [w[0]];
    for (let i = 0; i < p.length - 1; i++) {
      const a = p[i];
      const b = p[i + 1];
      const wa = w[Math.min(w.length - 1, i + 1)];
      if (i > 0) {
        np.push({ x: 0.75 * a.x + 0.25 * b.x, y: 0.75 * a.y + 0.25 * b.y });
        nw.push(wa);
      }
      if (i < p.length - 2) {
        np.push({ x: 0.25 * a.x + 0.75 * b.x, y: 0.25 * a.y + 0.75 * b.y });
        nw.push(wa);
      }
    }
    np.push(p[p.length - 1]);
    nw.push(w[w.length - 1]);
    p = np;
    w = nw;
  }
  return { p, w };
}

/** 굵기가 부드럽게 줄어드는 가지 몸통: 구간마다 그 굵기로 긋는다 */
function body(g: Ctx, s: { p: Pt[]; w: number[] }, scale: number, min: number) {
  for (let i = 1; i < s.p.length; i++) {
    const w0 = s.w[i - 1];
    const w1 = s.w[i];
    g.lineWidth = Math.max(min, ((w0 + w1) / 2) * scale);
    g.beginPath();
    g.moveTo(s.p[i - 1].x, s.p[i - 1].y);
    g.lineTo(s.p[i].x, s.p[i].y);
    g.stroke();
  }
}

function halo(g: Ctx, s: { p: Pt[]; w: number[] }, extra: number, style: string) {
  const avg = s.w.reduce((a, b) => a + b, 0) / Math.max(1, s.w.length);
  g.strokeStyle = style;
  g.lineWidth = avg + extra;
  g.beginPath();
  g.moveTo(s.p[0].x, s.p[0].y);
  for (let i = 1; i < s.p.length; i++) g.lineTo(s.p[i].x, s.p[i].y);
  g.stroke();
}

export function drawBackground(g: Ctx, w: number, h: number, dpr: number) {
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  const bg = g.createRadialGradient(w * 0.46, h * 0.42, 20, w * 0.5, h * 0.5, Math.max(w, h) * 0.75);
  bg.addColorStop(0, "#0b2030");
  bg.addColorStop(0.55, "#071520");
  bg.addColorStop(1, "#03060a");
  g.fillStyle = bg;
  g.fillRect(0, 0, w, h);
  const n = Math.round((w * h) / 3800);
  for (let i = 0; i < n; i++) {
    g.fillStyle = `rgba(200,235,255,${(0.08 + 0.3 * hash01(i, 41)).toFixed(2)})`;
    g.beginPath();
    g.arc(hash01(i, 42) * w, hash01(i, 43) * h, 0.3 + 0.7 * hash01(i, 44), 0, 7);
    g.fill();
  }
}

/** 이름표 알약(첫 화면의 drawPill 과 같은 모양) */
function drawPill(g: Ctx, a: BranchLabel, col: (a: number) => string, hot: boolean, ff: string) {
  const big = a.kind !== "mini";
  g.fillStyle = big ? "rgba(6,18,28,0.92)" : "rgba(4,11,18,0.8)";
  g.strokeStyle = hot ? "rgba(255,255,255,0.95)" : col(big ? 0.75 : 0.32);
  g.lineWidth = (big ? 1.1 : 0.8) * (a.h / 21);
  g.beginPath();
  if (typeof g.roundRect === "function") g.roundRect(a.x, a.y, a.w, a.h, a.h / 2);
  else g.rect(a.x, a.y, a.w, a.h);
  g.fill();
  g.stroke();
  const u = a.h / (big ? 21 : 17);
  g.textBaseline = "middle";
  g.textAlign = "left";
  g.font = `500 ${a.font}px ${ff}`;
  g.fillStyle = big ? "#f2fbff" : "rgba(226,244,252,0.96)";
  g.fillText(a.text, a.x + 8 * u, a.y + a.h / 2 + 0.5 * u);
  if (a.count) {
    g.font = `500 ${11 * u}px ${ff}`;
    g.fillStyle = col(0.95);
    g.fillText(a.count, a.x + 8 * u + a.nameW + 6 * u, a.y + a.h / 2 + 0.5 * u);
  }
}

/** 화면 글자가 이보다 작아지지 않는다(px) */
export const LABEL_MIN_PX = 11;

export interface LabelSpot {
  label: BranchLabel;
  /** 화면 px(왼쪽 위) */
  x: number;
  y: number;
  w: number;
  h: number;
  /** 화면 배율(계산 좌표의 이름표 크기 × k × 이 값) */
  s: number;
  /** 자리가 없어 숨김(마우스를 올리거나 버튼에 포커스가 가면 보인다) */
  hidden: boolean;
}

/**
 * 이름표의 화면 자리. 글자가 화면에서 LABEL_MIN_PX 보다 작아지면 그만큼 키우고(가운데 기준), 그래서 겹치면
 * 변경이 많은 곁가지부터 놓고 못 놓은 것은 숨긴다(첫 화면과 같은 규칙). 작은 가지 이름은 곁가지 이름 다음에 놓는다.
 */
export function screenLabels(L: BranchLayout, view: View): LabelSpot[] {
  const k = view.k;
  const count = (a: BranchLabel) => Number(a.count.replace(/,/g, "")) || 0;
  const order = [...L.labels].sort((a, b) => (a.kind === "mini" ? 1 : 0) - (b.kind === "mini" ? 1 : 0) || count(b) - count(a) || a.categoryId - b.categoryId || a.x - b.x);
  const placed: LabelSpot[] = [];
  const out: LabelSpot[] = [];
  for (const a of order) {
    const f = a.font * k; // 화면 글자 크기
    const s = f < LABEL_MIN_PX ? LABEL_MIN_PX / f : 1;
    const c = toScreen(view, { x: a.x + a.w / 2, y: a.y + a.h / 2 });
    const w = a.w * k * s;
    const h = a.h * k * s;
    const spot: LabelSpot = { label: a, x: c.x - w / 2, y: c.y - h / 2, w, h, s, hidden: false };
    spot.hidden = placed.some((b) => spot.x < b.x + b.w + 2 && b.x < spot.x + w + 2 && spot.y < b.y + b.h + 2 && b.y < spot.y + h + 2);
    if (!spot.hidden) placed.push(spot);
    out.push(spot);
  }
  return out;
}

/** 움직이지 않는 부분 전체. 확대·선택이 바뀔 때만 다시 그린다. */
export function drawStatic(g: Ctx, L: BranchLayout, view: View, w: number, h: number, dpr: number, state: DrawState) {
  drawBackground(g, w, h, dpr);
  const k = view.k;
  const [r, gg, b] = state.tint;
  const col = (a: number) => `rgba(${r},${gg},${b},${a})`;
  // 가지 둘레의 옅은 빛(첫 화면의 수관 빛)
  const c = toScreen(view, { x: (L.bounds.minX + L.bounds.maxX) / 2, y: (L.bounds.minY + L.bounds.maxY) / 2 });
  const cg = g.createRadialGradient(c.x, c.y, 10, c.x, c.y, Math.max(w, h) * 0.5);
  cg.addColorStop(0, "rgba(90,180,235,0.12)");
  cg.addColorStop(0.6, "rgba(70,140,220,0.05)");
  cg.addColorStop(1, "rgba(70,140,220,0)");
  g.fillStyle = cg;
  g.fillRect(0, 0, w, h);

  g.setTransform(k * dpr, 0, 0, k * dpr, view.tx * dpr, view.ty * dpr);
  g.lineCap = "round";
  g.lineJoin = "round";
  const px = 1 / k;
  const minW = (world: number, screen: number) => Math.max(world, screen * px);

  // 장식 잔가지(자료가 아니다: 가늘고 흐리게, 마디 없음)와 구슬 둘레 작은 가지
  for (const d of L.deco) {
    g.strokeStyle = col(d.a);
    g.lineWidth = minW(d.w, 0.6);
    g.beginPath();
    g.moveTo(d.p.x, d.p.y);
    g.quadraticCurveTo(d.c.x, d.c.y, d.e.x, d.e.y);
    g.stroke();
  }
  for (const m of L.minis) {
    g.strokeStyle = col(0.7);
    g.lineWidth = minW(1.3, 0.8);
    g.beginPath();
    g.moveTo(m.p.x, m.p.y);
    g.quadraticCurveTo(m.c.x, m.c.y, m.e.x, m.e.y);
    g.stroke();
  }

  // 원가지·곁가지·묶음: 번짐 세 겹 -> 몸통색 -> 밝은 속심
  const big = [{ p: L.trunk, w: L.trunkWidths }, ...L.boughs.map((x) => ({ p: x.path, w: x.widths })), ...L.limbs.map((x) => ({ p: x.path, w: x.widths }))].map((x) => smooth(x.p, x.w));
  big.forEach((s) => halo(g, s, 18, col(0.04)));
  big.forEach((s) => halo(g, s, 8, col(0.09)));
  big.forEach((s) => halo(g, s, 3, col(0.2)));

  // 자료 잔가지: 고른 자료가 이 화면에 있으면 나머지는 40%. 보이지 않는 오래된 변경이 있으면 밑동 쪽을 흐리게
  const selectedDoc = state.selectedDoc !== null && L.branches.some((b) => b.documentId === state.selectedDoc) ? state.selectedDoc : null;
  const dimmed = selectedDoc !== null;
  for (const br of L.branches) {
    const sel = br.documentId === selectedDoc;
    const alpha = dimmed && !sel ? 0.4 : 1;
    const lw = minW(sel ? 2.2 : br.small ? 1.1 : 1.3, sel ? 1.6 : 0.9);
    const cut = br.faded && br.nodes.length ? Math.max(0, br.nodes[0].s - (br.nodes[1] ? br.nodes[1].s - br.nodes[0].s : 8) * 0.6) : 0;
    let acc = 0;
    for (let i = 1; i < br.path.length; i++) {
      const a = br.path[i - 1];
      const z = br.path[i];
      const len = Math.hypot(z.x - a.x, z.y - a.y);
      const parts: Array<[Pt, Pt, number]> = [];
      if (cut > acc && cut < acc + len) {
        const f = (cut - acc) / len;
        const m = { x: a.x + (z.x - a.x) * f, y: a.y + (z.y - a.y) * f };
        parts.push([a, m, 0.28], [m, z, 1]);
      } else parts.push([a, z, acc + len <= cut ? 0.28 : 1]);
      for (const [p, q, f] of parts) {
        g.strokeStyle = col(0.16 * alpha * f);
        g.lineWidth = lw + 3 * px;
        g.beginPath();
        g.moveTo(p.x, p.y);
        g.lineTo(q.x, q.y);
        g.stroke();
        g.strokeStyle = col(0.82 * alpha * f);
        g.lineWidth = lw;
        g.stroke();
      }
      acc += len;
    }
  }

  const order = big.map((s, i) => ({ s, i, w: s.w[0] })).sort((a, z) => a.w - z.w);
  g.strokeStyle = col(0.97);
  order.forEach(({ s }) => body(g, s, 1, 0.8 * px));
  g.strokeStyle = "rgba(244,253,255,0.9)";
  order.forEach(({ s }) => body(g, s, 0.42, 0.4 * px));

  for (const d of L.dots) {
    g.fillStyle = col(+(d.a * 0.22).toFixed(2));
    g.beginPath();
    g.arc(d.x, d.y, minW(d.r * 2.6, 1.6), 0, 7);
    g.fill();
    g.fillStyle = `rgba(240,252,255,${d.a.toFixed(2)})`;
    g.beginPath();
    g.arc(d.x, d.y, minW(d.r, 0.6), 0, 7);
    g.fill();
  }
  for (const m of L.minis) {
    g.fillStyle = col(0.95);
    g.beginPath();
    g.arc(m.e.x, m.e.y, minW(2, 1.4), 0, 7);
    g.fill();
  }

  // 마디. 마지막 단계에 자료가 적으면 화면에서 반지름 4px 이상(빛 무늬의 점은 무늬 지름의 9/64)
  const minR = L.final && L.branches.length <= 12 ? 4 : 0;
  if (k < CRISP_BELOW) drawCrispNodes(g, L.branches, k, selectedDoc, minR);
  else
    for (const br of L.branches) {
      g.globalAlpha = dimmed && br.documentId !== selectedDoc ? 0.4 : 1;
      for (const n of br.nodes) {
        const st = nodeStyle(n.commit);
        const img = sprite(st.kind);
        if (!img) continue;
        const size = Math.max(nodeWorldSize(st.size * (br.small ? 2.6 : 3.2), k), (minR * 64) / 9 / k);
        g.drawImage(img, n.x - size / 2, n.y - size / 2, size, size);
      }
    }
  g.globalAlpha = 1;

  // 구슬(첫 화면과 같은 그림)
  for (const bo of L.boughs) {
    const o = bo.orb;
    if (!o) continue;
    const gr = g.createRadialGradient(o.x, o.y, 0, o.x, o.y, o.r * 3.6);
    gr.addColorStop(0, col(0.6));
    gr.addColorStop(0.4, col(0.2));
    gr.addColorStop(1, col(0));
    g.fillStyle = gr;
    g.beginPath();
    g.arc(o.x, o.y, o.r * 3.6, 0, 7);
    g.fill();
    g.fillStyle = col(1);
    g.beginPath();
    g.arc(o.x, o.y, o.r, 0, 7);
    g.fill();
    g.fillStyle = "#ffffff";
    g.beginPath();
    g.arc(o.x, o.y, o.r * 0.55, 0, 7);
    g.fill();
    if (state.hotCategory === bo.categoryId) {
      g.strokeStyle = "rgba(255,255,255,0.95)";
      g.lineWidth = 1.6 * px;
      g.beginPath();
      g.arc(o.x, o.y, o.r + 6, 0, 7);
      g.stroke();
    }
  }

  // 선택한 마디의 고리
  if (state.selectedCommit) {
    for (const br of L.branches) {
      const n = br.nodes.find((x) => x.commit.id === state.selectedCommit);
      if (!n) continue;
      g.beginPath();
      g.arc(n.x, n.y, nodeWorldSize(9, k), 0, Math.PI * 2);
      g.strokeStyle = "#ffffff";
      g.lineWidth = 1.6 * px;
      g.stroke();
      break;
    }
  }

  // 이름표: 화면 좌표로(글자 11px 아래로 줄이지 않는다). 숨긴 이름표는 그 곁가지에 마우스를 올리거나 포커스가 가면 보인다
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  for (const sp of screenLabels(L, view)) {
    const hot = sp.label.kind !== "mini" && state.hotCategory === sp.label.categoryId;
    if (sp.hidden && !hot) continue;
    const m = view.k * sp.s;
    drawPill(g, { ...sp.label, x: sp.x, y: sp.y, w: sp.w, h: sp.h, font: sp.label.font * m, nameW: sp.label.nameW * m }, col, hot, state.font);
  }

  // 마지막 단계: 자료 제목 이름표(화면 글자 크기). 서로·마디와 겹치지 않는 만큼만, 나머지는 마우스를 올리면
  if (L.final) drawTitles(g, L, view, dpr, w, h, state.font, col);
}

function drawTitles(g: Ctx, L: BranchLayout, view: View, dpr: number, w: number, h: number, ff: string, col: (a: number) => string) {
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.font = `500 11px ${ff}`;
  g.textBaseline = "middle";
  const nodes = L.branches.flatMap((b) => b.nodes.map((n) => toScreen(view, n)));
  const placed: Array<{ x: number; y: number; w: number; h: number }> = [];
  for (const br of [...L.branches].sort((a, b) => b.nodes.length - a.nodes.length || a.documentId - b.documentId)) {
    const p = br.path;
    const tip = toScreen(view, p[p.length - 1]);
    const prev = toScreen(view, p[Math.max(0, p.length - 2)]);
    const dx = tip.x - prev.x;
    const text = br.title.length > 18 ? `${br.title.slice(0, 17)}…` : br.title;
    const tw = (g.measureText(text) as TextMetrics | undefined)?.width ?? text.length * 6;
    const bw = tw + 12;
    const bh = 16;
    const x = dx < -2 ? tip.x - 6 - bw : dx > 2 ? tip.x + 6 : tip.x - bw / 2;
    const y = Math.abs(dx) > 2 ? tip.y - bh / 2 - 4 : tip.y - bh - 6;
    if (x < 4 || y < 40 || x + bw > w - 4 || y + bh > h - 4) continue;
    if (placed.some((q) => x < q.x + q.w + 3 && q.x < x + bw + 3 && y < q.y + q.h + 2 && q.y < y + bh + 2)) continue;
    if (nodes.some((n) => n.x > x - 4 && n.x < x + bw + 4 && n.y > y - 4 && n.y < y + bh + 4)) continue;
    placed.push({ x, y, w: bw, h: bh });
    g.fillStyle = "rgba(4,11,18,0.78)";
    g.strokeStyle = col(0.3);
    g.lineWidth = 0.8;
    g.beginPath();
    if (typeof g.roundRect === "function") g.roundRect(x, y, bw, bh, bh / 2);
    else g.rect(x, y, bw, bh);
    g.fill();
    g.stroke();
    g.fillStyle = "rgba(226,244,252,0.92)";
    g.textAlign = "left";
    g.fillText(text, x + 6, y + bh / 2 + 0.5);
  }
}

function pointAt(pts: Pt[], f: number): Pt {
  const i = Math.max(0, Math.min(pts.length - 1, f * (pts.length - 1)));
  const a = Math.floor(i);
  const b = Math.min(pts.length - 1, a + 1);
  const u = i - a;
  return { x: pts[a].x + (pts[b].x - pts[a].x) * u, y: pts[a].y + (pts[b].y - pts[a].y) * u };
}

/** 원가지 밑동에서 가지 끝으로 흐르는 빛(6초 주기): 원가지 -> 곁가지 -> 묶음 -> 자료 잔가지 */
export function drawFlow(g: Ctx, L: BranchLayout, view: View, dpr: number, timeMs: number) {
  const p = (timeMs % 6000) / 6000;
  g.setTransform(view.k * dpr, 0, 0, view.k * dpr, view.tx * dpr, view.ty * dpr);
  const img = sprite("person");
  if (!img) return;
  const dot = (pt: Pt, size: number, alpha: number) => {
    g.globalAlpha = alpha;
    g.drawImage(img, pt.x - size / 2, pt.y - size / 2, size, size);
  };
  const stage = (lo: number, hi: number) => (p >= lo && p <= hi ? (p - lo) / (hi - lo) : -1);
  const size = 16 / view.k;
  const trunkF = stage(0, 0.3);
  // 원가지의 화면 밖 부분(앞 4점)은 건너뛴다
  if (trunkF >= 0) dot(pointAt(L.trunk.slice(3), trunkF), size * 1.3, 0.9);
  const boughF = stage(0.25, 0.6);
  if (boughF >= 0) for (const b of L.boughs) dot(pointAt(b.path, boughF), size * 1.1, 0.8);
  const limbF = stage(0.5, 0.75);
  if (limbF >= 0) for (const b of L.limbs) dot(pointAt(b.path, limbF), size, 0.75);
  const branchF = stage(0.7, 1);
  if (branchF >= 0) for (const b of L.branches) dot(pointAt(b.path, branchF), size * 0.9, 0.7);
  g.globalAlpha = 1;
}

export function drawHover(g: Ctx, view: View, dpr: number, p: Pt | null) {
  if (!p) return;
  g.setTransform(view.k * dpr, 0, 0, view.k * dpr, view.tx * dpr, view.ty * dpr);
  g.beginPath();
  g.arc(p.x, p.y, nodeWorldSize(8, view.k), 0, Math.PI * 2);
  g.strokeStyle = "rgba(143,233,255,0.9)";
  g.lineWidth = 1.2 / view.k;
  g.stroke();
}
