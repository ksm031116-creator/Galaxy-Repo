// 첫 화면 카테고리 나무 그리기. 소유자가 승인한 예상 그림의 그리기 순서·색·굵기를 그대로 따른다.
// 좌표는 layoutOverview 의 계산 좌표계(높이 620)다. 부르는 쪽이 배율(dpr·칸 크기)과 위치를 정해 둔다.
import { colorOf, cub, type Limb, type OverviewLabel, type OverviewLayout } from "../core/overviewTree";

type Ctx = CanvasRenderingContext2D;

const rgba = (L: OverviewLayout, top: number, a: number) => {
  const h = colorOf(L, top);
  return `rgba(${h[0]},${h[1]},${h[2]},${a})`;
};
const glowOf = (L: OverviewLayout, top: number) => (top < 0 ? 1 : L.tops[top].glow);

function body(g: Ctx, l: Limb, scale: number) {
  const N = 22;
  let p = cub(l, 0);
  for (let i = 1; i <= N; i++) {
    const q = cub(l, i / N);
    const m = (i - 0.5) / N;
    const w = l.flare ? l.w1 + (l.w0 - l.w1) * Math.pow(1 - m, 2.2) : l.w0 + (l.w1 - l.w0) * m;
    g.lineWidth = Math.max(0.6, w * scale);
    g.beginPath();
    g.moveTo(p[0], p[1]);
    g.lineTo(q[0], q[1]);
    g.stroke();
    p = q;
  }
}

function halo(g: Ctx, l: Limb, extra: number, style: string) {
  g.strokeStyle = style;
  g.lineWidth = (l.w0 + l.w1) / 2 + extra;
  g.beginPath();
  g.moveTo(l.A[0], l.A[1]);
  g.bezierCurveTo(l.P1[0], l.P1[1], l.P2[0], l.P2[1], l.B[0], l.B[1]);
  g.stroke();
}

/** 이름표 알약 하나(큰 가지는 크게, 구슬은 작게). hot 이면 흰 테두리 */
export function drawPill(g: Ctx, L: OverviewLayout, a: OverviewLabel, hot: boolean, ff: string) {
  const big = a.kind === "top";
  g.fillStyle = big ? "rgba(6,18,28,0.92)" : "rgba(4,11,18,0.8)";
  g.strokeStyle = hot ? "rgba(255,255,255,0.95)" : rgba(L, a.top, big ? 0.85 : 0.32);
  g.lineWidth = big ? 1.2 : 0.8;
  g.beginPath();
  if (typeof g.roundRect === "function") g.roundRect(a.x, a.y, a.w, a.h, a.h / 2);
  else g.rect(a.x, a.y, a.w, a.h);
  g.fill();
  g.stroke();
  g.textBaseline = "middle";
  g.textAlign = "left";
  g.font = `500 ${a.font}px ${ff}`;
  g.fillStyle = big ? "#f2fbff" : "rgba(226,244,252,0.96)";
  g.fillText(a.text, a.x + (big ? 10 : 8), a.y + a.h / 2 + 0.5);
  g.font = `500 11px ${ff}`;
  g.fillStyle = rgba(L, a.top, 0.95);
  g.fillText(a.count, a.x + (big ? 10 : 8) + a.nameW + (big ? 6 : 5), a.y + a.h / 2 + 0.5);
}

/** 마우스를 올린(또는 키보드로 고른) 카테고리: 구슬 둘레 고리와 밝은 이름표(숨겨진 이름표도 이때 보인다) */
export function drawHot(g: Ctx, L: OverviewLayout, a: OverviewLabel, ff: string) {
  if (a.kind === "orb") {
    g.strokeStyle = "rgba(255,255,255,0.95)";
    g.lineWidth = 1.6;
    g.beginPath();
    g.arc(a.anchor.x, a.anchor.y, a.anchor.r + 6, 0, 7);
    g.stroke();
  }
  drawPill(g, L, a, true, ff);
}

/**
 * 나무 전체(정지 그림). area 는 칠할 바탕의 범위(계산 좌표) — 칸이 계산 상자보다 크면 바탕을 끝까지 칠한다.
 */
export function drawOverview(g: Ctx, L: OverviewLayout, ff: string, area = { x: 0, y: 0, w: L.width, h: L.height }) {
  const cx = L.O[0];
  const by = L.BASE[1] + 14; // 빛 웅덩이·동심원의 중심(그림의 538)
  g.lineCap = "round";
  g.lineJoin = "round";

  const bg = g.createRadialGradient(cx, 330, 30, cx, 330, 480);
  bg.addColorStop(0, "#0b2030");
  bg.addColorStop(0.55, "#071520");
  bg.addColorStop(1, "#03060a");
  g.fillStyle = bg;
  g.fillRect(area.x, area.y, area.w, area.h);
  for (const s of L.stars) {
    g.fillStyle = `rgba(200,235,255,${s.a.toFixed(2)})`;
    g.beginPath();
    g.arc(s.x, s.y, s.r, 0, 7);
    g.fill();
  }
  const cg = g.createRadialGradient(cx, 250, 10, cx, 250, 300);
  cg.addColorStop(0, "rgba(90,180,235,0.16)");
  cg.addColorStop(0.6, "rgba(70,140,220,0.06)");
  cg.addColorStop(1, "rgba(70,140,220,0)");
  g.fillStyle = cg;
  g.fillRect(area.x, area.y, area.w, area.h);
  const pool = g.createRadialGradient(cx, by, 4, cx, by, 150);
  pool.addColorStop(0, "rgba(120,215,255,0.22)");
  pool.addColorStop(1, "rgba(120,215,255,0)");
  g.save();
  g.translate(0, by);
  g.scale(1, 0.2);
  g.translate(0, -by);
  g.fillStyle = pool;
  g.beginPath();
  g.arc(cx, by, 150, 0, 7);
  g.fill();
  g.restore();
  [58, 100, 150, 208, 276, 350].forEach((rx, i) => {
    g.strokeStyle = `rgba(160,220,255,${(0.16 - i * 0.02).toFixed(3)})`;
    g.lineWidth = 1;
    g.beginPath();
    g.ellipse(cx, by, rx, rx * 0.15, 0, 0, 7);
    g.stroke();
  });

  L.roots.forEach((l) => halo(g, l, 9, "rgba(58,160,216,0.06)"));
  L.roots.forEach((l) => halo(g, l, 3, "rgba(143,233,255,0.13)"));
  g.strokeStyle = "rgba(150,214,238,0.92)";
  L.roots.forEach((l) => body(g, l, 1));
  g.strokeStyle = "rgba(240,252,255,0.85)";
  L.roots.forEach((l) => body(g, l, 0.4));

  for (const t of L.twigs) {
    g.strokeStyle = rgba(L, t.top, t.a);
    g.lineWidth = t.w;
    g.beginPath();
    g.moveTo(t.p[0], t.p[1]);
    g.quadraticCurveTo(t.c[0], t.c[1], t.e[0], t.e[1]);
    g.stroke();
  }
  for (const t of L.minis) {
    g.strokeStyle = rgba(L, t.top, 0.7);
    g.lineWidth = 1.3;
    g.beginPath();
    g.moveTo(t.p[0], t.p[1]);
    g.quadraticCurveTo(t.c[0], t.c[1], t.e[0], t.e[1]);
    g.stroke();
  }

  const all = [L.trunk, ...L.limbs];
  all.forEach((l) => halo(g, l, 18, rgba(L, l.top, +(0.04 * glowOf(L, l.top)).toFixed(3))));
  all.forEach((l) => halo(g, l, 8, rgba(L, l.top, +(0.09 * glowOf(L, l.top)).toFixed(3))));
  all.forEach((l) => halo(g, l, 3, rgba(L, l.top, +(0.2 * glowOf(L, l.top)).toFixed(3))));
  const sorted = L.limbs.slice().sort((a, b) => a.w0 - b.w0);
  sorted.forEach((l) => {
    g.strokeStyle = l.top < 0 ? "rgba(158,218,240,0.97)" : rgba(L, l.top, 0.97);
    body(g, l, 1);
  });
  g.strokeStyle = "rgba(158,218,240,0.97)";
  body(g, L.trunk, 1);
  g.strokeStyle = "rgba(244,253,255,0.9)";
  sorted.forEach((l) => body(g, l, 0.42));
  body(g, L.trunk, 0.36);

  for (const d of L.dots) {
    g.fillStyle = rgba(L, d.top, +(d.a * 0.22).toFixed(2));
    g.beginPath();
    g.arc(d.x, d.y, d.r * 2.6, 0, 7);
    g.fill();
    g.fillStyle = `rgba(240,252,255,${d.a.toFixed(2)})`;
    g.beginPath();
    g.arc(d.x, d.y, d.r, 0, 7);
    g.fill();
  }
  for (const t of L.minis) {
    g.fillStyle = rgba(L, t.top, 0.95);
    g.beginPath();
    g.arc(t.e[0], t.e[1], 2, 0, 7);
    g.fill();
  }

  for (const o of L.orbs) {
    const glow = glowOf(L, o.top);
    const gr = g.createRadialGradient(o.x, o.y, 0, o.x, o.y, o.r * 3.6);
    gr.addColorStop(0, rgba(L, o.top, +(0.6 * glow).toFixed(3)));
    gr.addColorStop(0.4, rgba(L, o.top, +(0.2 * glow).toFixed(3)));
    gr.addColorStop(1, rgba(L, o.top, 0));
    g.fillStyle = gr;
    g.beginPath();
    g.arc(o.x, o.y, o.r * 3.6, 0, 7);
    g.fill();
    g.fillStyle = rgba(L, o.top, 1);
    g.beginPath();
    g.arc(o.x, o.y, o.r, 0, 7);
    g.fill();
    g.fillStyle = "#ffffff";
    g.beginPath();
    g.arc(o.x, o.y, o.r * 0.55, 0, 7);
    g.fill();
  }

  // 구슬에서 떨어져 놓인 이름표는 가는 선으로 잇는다
  for (const a of L.labels) {
    if (a.hidden || a.kind === "top") continue;
    const nx = Math.max(a.x, Math.min(a.anchor.x, a.x + a.w));
    const ny = Math.max(a.y, Math.min(a.anchor.y, a.y + a.h));
    if (Math.hypot(a.anchor.x - nx, a.anchor.y - ny) > a.anchor.r + 11) {
      g.strokeStyle = rgba(L, a.top, 0.5);
      g.lineWidth = 0.8;
      g.beginPath();
      g.moveTo(a.anchor.x, a.anchor.y);
      g.lineTo(nx, ny);
      g.stroke();
    }
  }
  for (const a of L.labels) if (!a.hidden) drawPill(g, L, a, false, ff);
}
