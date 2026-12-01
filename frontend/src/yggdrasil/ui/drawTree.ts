// 2D 캔버스로 나무를 그린다. 그림자 번짐(shadowBlur) 대신 "넓고 옅은 선 + 가늘고 밝은 선" 두 겹과 미리 만든 빛 무늬(sprite)로 빛을 낸다.
import type { LaidBranch, Pt, TreeLayout } from "../core/layout";
import { nodeScreenPx, nodeStyle, NODE_COLORS, type NodeKind } from "../core/nodeStyle";
import type { View } from "../core/view";

export interface DrawState {
  /** 선택된 자료(없으면 null). 있으면 그 가지만 밝고 나머지는 40% */
  selectedDoc: number | null;
  selectedCommit: string | null;
  /** 가지 색(첫 화면에서 이 가지가 받은 얼음빛 색). 있으면 첫 화면처럼 "몸통색 + 밝은 속심" 두 겹에 빛 번짐 세 겹으로 그린다 */
  tint?: [number, number, number];
}

const BG_EDGE = "#03060a";
const BG_CENTER = "#0a1a24";

function strokePath(ctx: CanvasRenderingContext2D, pts: Pt[]) {
  ctx.moveTo(pts[0].x, pts[0].y);
  for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
}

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

/** 작게 볼 때의 마디: 모양(원/마름모/고리)과 색은 같고, 화면 지름은 nodeScreenPx(최소 3px). 같은 모양·밝기끼리 한 번에 그린다. */
function drawCrispNodes(ctx: CanvasRenderingContext2D, branches: LaidBranch[], k: number, selectedDoc: number | null) {
  const groups: Array<{ alpha: number; list: LaidBranch[] }> =
    selectedDoc === null
      ? [{ alpha: 1, list: branches }]
      : [
          { alpha: 0.4, list: branches.filter((b) => b.documentId !== selectedDoc) },
          { alpha: 1, list: branches.filter((b) => b.documentId === selectedDoc) },
        ];
  for (const { alpha, list } of groups) {
    ctx.globalAlpha = alpha;
    for (const kind of ["person", "ai", "restore"] as const) {
      ctx.beginPath();
      for (const b of list)
        for (const n of b.nodes) {
          const st = nodeStyle(n.commit);
          if (st.kind !== kind) continue;
          const r = nodeScreenPx(st.size, k) / 2 / k;
          if (kind === "ai") {
            ctx.moveTo(n.x, n.y - r * 1.2);
            ctx.lineTo(n.x + r * 1.2, n.y);
            ctx.lineTo(n.x, n.y + r * 1.2);
            ctx.lineTo(n.x - r * 1.2, n.y);
            ctx.closePath();
          } else {
            ctx.moveTo(n.x + r, n.y);
            ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
          }
        }
      if (kind === "restore") {
        ctx.strokeStyle = NODE_COLORS.restore;
        ctx.lineWidth = 1.2 / k;
        ctx.stroke();
      } else {
        ctx.fillStyle = NODE_COLORS[kind];
        ctx.fill();
      }
    }
  }
  ctx.globalAlpha = 1;
}

/** 노드를 화면에서 거의 일정한 크기로 보이게 하는 세계 단위 크기 */
export function nodeWorldSize(size: number, k: number): number {
  return (size * Math.max(0.6, Math.min(1.8, Math.sqrt(k)))) / k;
}

export function drawBackground(ctx: CanvasRenderingContext2D, w: number, h: number) {
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  const g = ctx.createRadialGradient(w / 2, h * 0.55, 10, w / 2, h * 0.55, Math.max(w, h) * 0.75);
  g.addColorStop(0, BG_CENTER);
  g.addColorStop(1, BG_EDGE);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
}

/** 움직이지 않는 부분 전체(바탕, 원가지, 곁가지, 자료 가지, 마디). 확대·선택이 바뀔 때만 다시 그린다. */
export function drawStatic(ctx: CanvasRenderingContext2D, layout: TreeLayout, view: View, w: number, h: number, dpr: number, state: DrawState) {
  drawBackground(ctx, w * dpr, h * dpr);
  ctx.setTransform(view.k * dpr, 0, 0, view.k * dpr, view.tx * dpr, view.ty * dpr);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const px = 1 / view.k;

  const glowLine = (pts: Pt[], width: number, alpha: number) => {
    ctx.beginPath();
    strokePath(ctx, pts);
    ctx.strokeStyle = `rgba(58,160,216,${0.16 * alpha})`;
    ctx.lineWidth = (width + 9) * px;
    ctx.stroke();
    ctx.strokeStyle = `rgba(143,233,255,${0.32 * alpha})`;
    ctx.lineWidth = (width + 3.5) * px;
    ctx.stroke();
    ctx.strokeStyle = `rgba(242,253,255,${alpha})`;
    ctx.lineWidth = width * px;
    ctx.stroke();
  };
  // 굵기가 꼭짓점마다 다른 가지: 구간마다 그 시작 굵기로 긋는다(밑동이 굵고 끝이 가늘다)
  const taper = (pts: Pt[], widths: number[], alpha: number) => {
    for (let i = 1; i < pts.length; i++) glowLine([pts[i - 1], pts[i]], widths[i], alpha);
  };

  // 원가지(화면 아래 밖에서 들어온다) -> 곁가지 -> 그 아래 가지. 뿌리와 바닥은 이 화면(확대한 가지)에 그리지 않는다.
  const big: Array<{ path: Pt[]; widths: number[] }> = [{ path: layout.trunk, widths: layout.trunkWidths }, ...layout.boughs, ...layout.limbs];
  if (state.tint) {
    // 첫 화면(drawOverview)과 같은 질감: 번짐 세 겹(굵기 +18/+8/+3, 옅게) -> 몸통색 -> 밝은 속심(굵기 0.42)
    const [r, g, b] = state.tint;
    const col = (a: number) => `rgba(${r},${g},${b},${a})`;
    const pass = (style: string, scale: number, extra: number) => {
      ctx.strokeStyle = style;
      for (const l of big)
        for (let i = 1; i < l.path.length; i++) {
          ctx.lineWidth = Math.max(0.6, l.widths[i] * scale + extra) * px;
          ctx.beginPath();
          ctx.moveTo(l.path[i - 1].x, l.path[i - 1].y);
          ctx.lineTo(l.path[i].x, l.path[i].y);
          ctx.stroke();
        }
    };
    pass(col(0.04), 1, 18);
    pass(col(0.09), 1, 8);
    pass(col(0.2), 1, 3);
    pass(col(0.97), 1, 0);
    pass("rgba(244,253,255,0.9)", 0.42, 0);
  } else {
    taper(layout.trunk, layout.trunkWidths, 1);
    for (const b of layout.boughs) taper(b.path, b.widths, 0.95);
    for (const b of layout.limbs) taper(b.path, b.widths, 0.9);
  }

  // 자료 가지: 선택이 있으면 나머지는 40%. 같은 밝기끼리 한 번에 그어 비용을 줄인다.
  const dimmed = state.selectedDoc !== null;
  // 작게 볼 때는 바깥 빛을 좁혀 이웃 가지와 번져 붙지 않게 한다
  const halo = view.k < CRISP_BELOW ? 2 : 5;
  const batch = (list: LaidBranch[], alpha: number, width: number) => {
    if (!list.length) return;
    ctx.beginPath();
    for (const b of list) strokePath(ctx, b.path);
    ctx.strokeStyle = `rgba(58,160,216,${0.14 * alpha})`;
    ctx.lineWidth = (width + halo) * px;
    ctx.stroke();
    ctx.strokeStyle = `rgba(143,233,255,${0.8 * alpha})`;
    ctx.lineWidth = width * px;
    ctx.stroke();
    ctx.beginPath();
    for (const b of list) for (const tw of b.twigs) strokePath(ctx, tw);
    ctx.strokeStyle = `rgba(190,240,255,${0.35 * alpha})`;
    ctx.lineWidth = 0.7 * px;
    ctx.stroke();
  };
  const normal = layout.branches.filter((b) => b.documentId !== state.selectedDoc);
  batch(normal, dimmed ? 0.4 : 1, 1.3);
  const sel = layout.branches.filter((b) => b.documentId === state.selectedDoc);
  batch(sel, 1, 2.4);

  // 마디
  if (view.k < CRISP_BELOW) drawCrispNodes(ctx, layout.branches, view.k, state.selectedDoc);
  else {
    for (const b of layout.branches) {
      const isSel = b.documentId === state.selectedDoc;
      ctx.globalAlpha = dimmed && !isSel ? 0.4 : 1;
      for (const n of b.nodes) {
        const st = nodeStyle(n.commit);
        const img = sprite(st.kind);
        if (!img) continue;
        const size = nodeWorldSize(st.size * 3.2, view.k);
        ctx.drawImage(img, n.x - size / 2, n.y - size / 2, size, size);
      }
    }
  }
  ctx.globalAlpha = 1;

  // 선택한 마디의 고리
  if (state.selectedCommit) {
    for (const b of layout.branches) {
      const n = b.nodes.find((x) => x.commit.id === state.selectedCommit);
      if (!n) continue;
      ctx.beginPath();
      ctx.arc(n.x, n.y, nodeWorldSize(9, view.k), 0, Math.PI * 2);
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 1.6 * px;
      ctx.stroke();
      break;
    }
  }
}

function pointAt(pts: Pt[], f: number): Pt {
  const i = Math.max(0, Math.min(pts.length - 1, f * (pts.length - 1)));
  const a = Math.floor(i);
  const b = Math.min(pts.length - 1, a + 1);
  const u = i - a;
  return { x: pts[a].x + (pts[b].x - pts[a].x) * u, y: pts[a].y + (pts[b].y - pts[a].y) * u };
}

/** 원가지 밑동에서 가지 끝으로 흐르는 빛(6초 주기). 단계마다 시간 창을 나눠 원가지 -> 곁가지 -> 그 아래 가지 -> 자료 가지 순으로 이어진다. */
export function drawFlow(ctx: CanvasRenderingContext2D, layout: TreeLayout, view: View, dpr: number, timeMs: number) {
  const p = (timeMs % 6000) / 6000;
  ctx.setTransform(view.k * dpr, 0, 0, view.k * dpr, view.tx * dpr, view.ty * dpr);
  const img = sprite("person");
  if (!img) return;
  const dot = (pt: Pt, size: number, alpha: number) => {
    ctx.globalAlpha = alpha;
    ctx.drawImage(img, pt.x - size / 2, pt.y - size / 2, size, size);
  };
  const stage = (lo: number, hi: number) => (p >= lo && p <= hi ? (p - lo) / (hi - lo) : -1);
  const size = 16 / view.k;
  const trunkF = stage(0, 0.3);
  if (trunkF >= 0) dot(pointAt(layout.trunk, trunkF), size * 1.3, 0.9);
  const boughF = stage(0.25, 0.55);
  if (boughF >= 0) for (const b of layout.boughs) dot(pointAt(b.path, boughF), size * 1.1, 0.8);
  const limbF = stage(0.45, 0.75);
  if (limbF >= 0) for (const b of layout.limbs) dot(pointAt(b.path, limbF), size, 0.75);
  const branchF = stage(0.7, 1);
  if (branchF >= 0) for (const b of layout.branches) dot(pointAt(b.path, branchF), size * 0.9, 0.7);
  ctx.globalAlpha = 1;
}

export function drawHover(ctx: CanvasRenderingContext2D, view: View, dpr: number, p: Pt | null) {
  if (!p) return;
  ctx.setTransform(view.k * dpr, 0, 0, view.k * dpr, view.tx * dpr, view.ty * dpr);
  ctx.beginPath();
  ctx.arc(p.x, p.y, nodeWorldSize(8, view.k), 0, Math.PI * 2);
  ctx.strokeStyle = "rgba(143,233,255,0.9)";
  ctx.lineWidth = 1.2 / view.k;
  ctx.stroke();
}
