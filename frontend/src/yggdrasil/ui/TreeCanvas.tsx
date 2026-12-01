// 가지 화면(2D 캔버스): 첫 화면에서 누른 가지가 그대로 확대된 모습. 확대·이동·선택은 이 안에서만 다뤄 화면 전체가 다시 그려지지 않게 한다.
// 곁가지(카테고리)마다 진짜 버튼을 그 이름표 자리에 겹쳐 두고, 누르면 그쪽으로 커지며(0.45초) 한 단계 더 들어간다.
// 들어온 화면은 살짝 작은 상태에서 제자리로(0.2초), 위 단계로 나온 화면은 방금 있던 가지 자리를 중심으로 크게 시작해 줄어든다(0.3초).
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Minus, Plus, RotateCcw } from "lucide-react";
import { Button } from "../../components/ui/button";
import type { Commit, YggTree } from "../../shared/api/types";
import type { BranchScene } from "../core/branchScene";
import { commitSentence } from "../core/commitText";
import { layoutBranch, type BranchLabel, type BranchLayout, type LaidBranch, type Pt } from "../core/layout";
import type { MeasureText, RGB } from "../core/overviewTree";
import { distToSegment, fitBox, toScreen, toWorld, zoomAt, type View } from "../core/view";
import { drawFlow, drawHover, drawStatic, nodeWorldSize, screenLabels } from "./drawTree";

/** 들어온 화면의 움직임: in = 더 안쪽으로 들어옴, out = 위 단계로 나옴(from = 방금 있던 가지) */
export type Arrival = { kind: "in" } | { kind: "out"; from: number } | null;

export interface TreeCanvasProps {
  scene: BranchScene;
  /** 그릴 자료(X 와 마지막 단계 곁가지에 바로 든 자료). 그릴 자료가 없는 화면이면 null */
  tree: YggTree | null;
  selectedDoc: number | null;
  selectedCommit: string | null;
  onSelectCommit: (commit: Commit) => void;
  /** 잔가지를 눌렀을 때(그 자료의 가장 최근 변경을 고른다) */
  onSelectDocument: (documentId: number) => void;
  reducedMotion: boolean;
  onFps?: (fps: number) => void;
  /** 곁가지를 누르면 그 카테고리로 들어간다 */
  onEnterCategory: (categoryId: number) => void;
  tint: RGB;
  arrival?: Arrival;
}

type Hover = { kind: "node"; commit: Commit; x: number; y: number; at: Pt } | { kind: "branch"; branch: LaidBranch; x: number; y: number } | { kind: "bough"; categoryId: number; x: number; y: number } | null;

const DRAG_PX = 4;
/** 들어가기 확대(첫 화면과 같은 0.45초) */
export const ZOOM_MS = 450;
const ZOOM_SCALE = 1.6;
const IN_MS = 200;
const OUT_MS = 300;
/** 처음 보기에서 이보다 크게 키우지 않는다. 성긴 화면(곁가지 4개 이하, 마지막 단계 자료 12개 이하)은 더 키운다 */
const FIT_MAX = 1.6;
const FIT_MAX_SPARSE = 2.4;
/** 화면에 보이는 원가지 밑동 굵기: 칸 높이의 이만큼(560 칸에서 약 25px). 처음 보기 배율과 무관하게 맞춘다 */
const GIRTH_OF_HEIGHT = 0.045;
const sparse = (l: BranchLayout) => (l.final ? l.branches.length <= 12 : l.boughs.length <= 4);

const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

const sameHover = (a: Hover, b: Hover) =>
  a === b ||
  (!!a &&
    !!b &&
    a.kind === b.kind &&
    (a.kind === "node" ? a.commit.id === (b as typeof a).commit.id : a.kind === "branch" ? a.branch.documentId === (b as typeof a).branch.documentId : a.categoryId === (b as Extract<Hover, { kind: "bough" }>)!.categoryId));

/** 화면 점에서 가리키는 것: 마디 -> 곁가지(구슬·이름표) -> 잔가지 */
export function findHit(layout: BranchLayout, view: View, screen: Pt): Hover {
  const w = toWorld(view, screen);
  let best: { commit: Commit; at: Pt; d: number } | null = null;
  const reach = nodeWorldSize(7, view.k) + 3 / view.k;
  for (const b of layout.branches)
    for (const n of b.nodes) {
      const d = Math.hypot(n.x - w.x, n.y - w.y);
      if (d <= reach && (!best || d < best.d)) best = { commit: n.commit, at: { x: n.x, y: n.y }, d };
    }
  if (best) return { kind: "node", commit: best.commit, at: best.at, x: screen.x, y: screen.y };
  for (const a of layout.labels) if (a.kind !== "mini" && w.x >= a.x && w.x <= a.x + a.w && w.y >= a.y && w.y <= a.y + a.h) return { kind: "bough", categoryId: a.categoryId, x: screen.x, y: screen.y };
  for (const b of layout.boughs) if (b.orb && Math.hypot(b.orb.x - w.x, b.orb.y - w.y) <= Math.max(b.orb.r + 6, 12 / view.k)) return { kind: "bough", categoryId: b.categoryId, x: screen.x, y: screen.y };
  let near: { branch: LaidBranch; d: number } | null = null;
  const lim = 6 / view.k;
  for (const b of layout.branches)
    for (let i = 1; i < b.path.length; i++) {
      const d = distToSegment(w, b.path[i - 1], b.path[i]);
      if (d <= lim && (!near || d < near.d)) near = { branch: b, d };
    }
  return near ? { kind: "branch", branch: near.branch, x: screen.x, y: screen.y } : null;
}

/** 처음 보기(가지 전체가 보이게, FIT_MAX 배보다 키우지 않는다) */
export const initialView = (l: BranchLayout, w: number, h: number) => fitBox(l.bounds, w, h, sparse(l) ? FIT_MAX_SPARSE : FIT_MAX);

/**
 * 칸 크기에 맞춘 배치: 한 번 놓아 보고, 처음 보기에서 많이 줄어들면 이름표·작은 마디를 그만큼 키워(최대 3배) 다시 놓는다.
 * 크게 줄여 보는 가지에서도 글자가 읽히고 마디가 한 알씩 보이게 한다.
 * base(기본 배치)는 칸 크기와 무관하니, 화면은 한 번 만들어 둔 것을 넘겨 칸 크기가 바뀔 때 다시 돌지 않게 한다.
 */
export function layoutFor(scene: BranchScene, tree: YggTree | null, box: { w: number; h: number }, measure: MeasureText, base = layoutBranch(scene, tree, { measure })): BranchLayout {
  if (box.w <= 0 || box.h <= 0) return base;
  const k1 = initialView(base, box.w, box.h).k;
  const unit = Math.max(1, Math.min(3, Math.round((1 / k1) * 10) / 10));
  // 원가지 밑동이 화면에서 칸 높이의 4.5% 가 되게: 한 번 놓아 본 배율로 굵기를 정하고, 굵어져 배율이 줄면 한 번 더 맞춘다
  const want = GIRTH_OF_HEIGHT * box.h;
  const first = layoutBranch(scene, tree, { measure, unit, girth: want / k1 });
  const k2 = initialView(first, box.w, box.h).k;
  return Math.abs(k2 - k1) / k1 < 0.08 ? first : layoutBranch(scene, tree, { measure, unit, girth: want / k2 });
}

/** 칸 크기를 알기 전(아무것도 그리지 않는다) */
const EMPTY_LAYOUT: BranchLayout = { final: false, heading: 0, trunk: [], trunkWidths: [], boughs: [], limbs: [], branches: [], labels: [], minis: [], deco: [], dots: [], nodeCount: 0, bounds: { minX: 0, minY: 0, maxX: 0, maxY: 0 }, unit: 1 };
/** 창 크기를 끄는 동안에는 배율만 맞추고, 이만큼 멈춘 뒤 한 번만 다시 배치한다 */
export const RESIZE_SETTLE_MS = 150;

/** 글자 폭을 잴 수 없을 때(캔버스가 없는 환경)의 어림 */
export const guessText: MeasureText = (text, px) => px * 0.6 * text.length;

/** 확대 움직임 한 장면의 변환: 초점(화면 점)이 가운데로 오며 e(0~1)만큼 커진다 */
function zoomTransform(e: number, f: Pt, w: number, h: number) {
  const s = 1 + ZOOM_SCALE * e;
  return { s, tx: f.x + (w / 2 - f.x) * e - s * f.x, ty: f.y + (h / 2 - f.y) * e - s * f.y };
}

export function TreeCanvas({ scene, tree, selectedDoc, selectedCommit, onSelectCommit, onSelectDocument, reducedMotion, onFps, onEnterCategory, tint, arrival = null }: TreeCanvasProps) {
  const { t } = useTranslation();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const view = useRef<View>({ k: 1, tx: 0, ty: 0 });
  const size = useRef({ w: 0, h: 0 });
  const [box, setBox] = useState({ w: 0, h: 0 });
  const boxRef = useRef(box);
  boxRef.current = box;
  const settle = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const touched = useRef(false);
  const cache = useRef<HTMLCanvasElement | null>(null);
  const dirty = useRef(true);
  const hoverRef = useRef<Hover>(null);
  const drag = useRef<{ x: number; y: number; tx: number; ty: number; moved: boolean } | null>(null);
  const [hover, setHover] = useState<Hover>(null);
  const [, setTick] = useState(0);
  const tipRef = useRef<HTMLDivElement>(null);
  const font = useRef("sans-serif");
  const [zoom, setZoom] = useState<{ id: number; focus: Pt } | null>(null);
  /** 지금 도는 움직임(그리기는 이 ref 를 읽는다) */
  const anim = useRef<{ kind: "zoom" | "in" | "out"; start: number; focus: Pt } | null>(null);

  const measureText = useMemo<MeasureText>(() => {
    let ctx: CanvasRenderingContext2D | null = null;
    return (text, px) => {
      if (!ctx) ctx = document.createElement("canvas").getContext("2d");
      if (!ctx) return 0;
      ctx.font = `500 ${px}px ${font.current}`;
      const m = ctx.measureText(text) as TextMetrics | undefined;
      return m?.width ?? 0;
    };
  }, []);
  const safeMeasure = useCallback<MeasureText>((text, px) => {
    const w = measureText(text, px);
    return Number.isFinite(w) && w > 0 ? w : guessText(text, px);
  }, [measureText]);
  // 칸 크기를 알기 전에는 배치하지 않는다. 기본 배치는 칸 크기와 무관하므로 자료가 바뀔 때만 다시 돈다
  const known = box.w > 0 && box.h > 0;
  const base = useMemo(() => (known ? layoutBranch(scene, tree, { measure: safeMeasure }) : null), [scene, tree, safeMeasure, known]);
  const layout = useMemo(() => (base ? layoutFor(scene, tree, box, safeMeasure, base) : EMPTY_LAYOUT), [scene, tree, box, safeMeasure, base]);

  const [hot, setHot] = useState<number | null>(null);
  const state = useMemo(() => ({ selectedDoc, selectedCommit, tint, hotCategory: hot, font: font.current }), [selectedDoc, selectedCommit, tint, hot]);
  const stateRef = useRef(state);
  stateRef.current = state;
  const layoutRef = useRef(layout);
  layoutRef.current = layout;
  const redraw = useRef<() => void>(() => {});

  const measure = useCallback(() => {
    const el = canvas.current;
    if (!el) return;
    font.current = getComputedStyle(el).fontFamily || "sans-serif";
    const r = el.getBoundingClientRect();
    const next = { w: Math.round(r.width), h: Math.round(r.height) };
    size.current = next;
    // 처음 크기를 알면 바로 배치하고, 그다음 크기 변화는 멈춘 뒤(RESIZE_SETTLE_MS) 한 번만 다시 배치한다(그동안은 아래에서 배율만 맞춘다)
    clearTimeout(settle.current);
    const b = boxRef.current;
    if (!(Math.abs(b.w - next.w) < 20 && Math.abs(b.h - next.h) < 20)) {
      if (b.w <= 0 || b.h <= 0 || next.w <= 0 || next.h <= 0) setBox(next);
      else settle.current = setTimeout(() => setBox(next), RESIZE_SETTLE_MS);
    }
    const dpr = window.devicePixelRatio || 1;
    el.width = Math.max(1, Math.round(r.width * dpr));
    el.height = Math.max(1, Math.round(r.height * dpr));
    if (!touched.current && r.width > 0) view.current = initialView(layoutRef.current, r.width, r.height);
    dirty.current = true;
    setTick((n) => n + 1);
    redraw.current();
  }, []);

  const applyView = (v: View, byUser = true) => {
    touched.current = byUser;
    view.current = v;
    dirty.current = true;
    setTick((n) => n + 1);
    redraw.current();
  };
  const reset = () => applyView(initialView(layout, size.current.w, size.current.h), false);
  const zoomBy = (f: number) => applyView(zoomAt(view.current, f, size.current.w / 2, size.current.h / 2));

  // 그리기: 정지 그림은 따로 모아 두고(cache), 움직이는 빛·마우스 올림·화면 전환 움직임만 매 프레임 덧그린다.
  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext("2d") ?? null;
    let raf = 0;
    let frames = 0;
    let last = performance.now();
    let stopped = false;
    const paint = (now: number) => {
      if (!el || !ctx) return;
      const dpr = window.devicePixelRatio || 1;
      const { w, h } = size.current;
      if (w === 0) return;
      if (dirty.current || !cache.current) {
        const off = cache.current ?? document.createElement("canvas");
        off.width = el.width;
        off.height = el.height;
        const octx = off.getContext("2d");
        if (octx) drawStatic(octx, layoutRef.current, view.current, w, h, dpr, stateRef.current);
        cache.current = off;
        dirty.current = false;
      }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
      const a = anim.current;
      if (a) {
        const dur = a.kind === "zoom" ? ZOOM_MS : a.kind === "in" ? IN_MS : OUT_MS;
        const p = Math.min(1, (now - a.start) / dur);
        let tr = { s: 1, tx: 0, ty: 0 };
        let alpha = 1;
        if (a.kind === "zoom") {
          tr = zoomTransform(ease(p), toScreen(view.current, a.focus), w, h);
          alpha = 1 - 0.55 * ease(p);
        } else if (a.kind === "in") {
          const s = 0.92 + 0.08 * ease(p);
          tr = { s, tx: (w / 2) * (1 - s), ty: (h / 2) * (1 - s) };
          alpha = ease(p);
        } else {
          tr = zoomTransform(1 - ease(p), toScreen(view.current, a.focus), w, h);
          alpha = 0.45 + 0.55 * ease(p);
        }
        ctx.fillStyle = "#03060a";
        ctx.fillRect(0, 0, el.width, el.height);
        ctx.globalAlpha = alpha;
        ctx.setTransform(dpr * tr.s, 0, 0, dpr * tr.s, dpr * tr.tx, dpr * tr.ty);
        ctx.drawImage(cache.current, 0, 0, w, h);
        ctx.globalAlpha = 1;
        if (p >= 1 && a.kind !== "zoom") anim.current = null;
        return;
      }
      ctx.drawImage(cache.current, 0, 0);
      if (!reducedMotion) drawFlow(ctx, layoutRef.current, view.current, dpr, now);
      const h0 = hoverRef.current;
      drawHover(ctx, view.current, dpr, h0 && h0.kind === "node" ? h0.at : null);
    };
    let pending = false;
    function requestFrameOnce() {
      if (pending) return;
      pending = true;
      requestAnimationFrame((n) => {
        pending = false;
        paint(n);
      });
    }
    const loop = (now: number) => {
      paint(now);
      frames++;
      if (now - last >= 1000) {
        onFps?.(Math.round((frames * 1000) / (now - last)));
        frames = 0;
        last = now;
      }
      raf = requestAnimationFrame(loop);
    };
    if (!reducedMotion && ctx) {
      redraw.current = () => {};
      raf = requestAnimationFrame(loop);
    } else {
      redraw.current = () => {
        if (!stopped) requestFrameOnce();
      };
      requestFrameOnce();
    }
    return () => {
      stopped = true;
      cancelAnimationFrame(raf);
    };
  }, [reducedMotion, onFps]);

  // 크기는 그리기 전에(useLayoutEffect) 재서 첫 화면부터 칸에 맞춘 배치로 그린다
  useLayoutEffect(() => {
    measure();
    const ro = new ResizeObserver(measure);
    if (wrap.current) ro.observe(wrap.current);
    return () => {
      ro.disconnect();
      clearTimeout(settle.current);
    };
  }, [measure]);

  // 배치가 바뀌면(자료가 새로 오거나 이름표 배율이 바뀌면) 사용자가 움직이기 전이라면 처음 위치로 맞춘다
  useEffect(() => {
    if (!touched.current && size.current.w > 0) view.current = initialView(layout, size.current.w, size.current.h);
    dirty.current = true;
    setTick((n) => n + 1);
    redraw.current();
  }, [layout, state]);

  // 화면에 들어온 움직임(한 번만, 칸 크기를 알아 처음 배치한 뒤). 움직임 줄이기면 바로 보인다
  const arrivalRef = useRef(arrival);
  useEffect(() => {
    const a = arrivalRef.current;
    if (reducedMotion || !a || layout === EMPTY_LAYOUT) return;
    arrivalRef.current = null;
    if (a.kind === "in") anim.current = { kind: "in", start: performance.now(), focus: { x: 0, y: 0 } };
    else {
      const b = layoutRef.current.boughs.find((x) => x.categoryId === a.from);
      if (b) anim.current = { kind: "out", start: performance.now(), focus: b.focus };
    }
  }, [layout]); // eslint-disable-line react-hooks/exhaustive-deps

  // 들어가기 확대: 확대 상태에만 묶는다. 끝나면 들어간다(그리기는 ref 로 읽어 도중에 자료가 와도 처음부터 다시 하지 않는다)
  const enterRef = useRef(onEnterCategory);
  enterRef.current = onEnterCategory;
  useEffect(() => {
    if (!zoom) return;
    anim.current = { kind: "zoom", start: performance.now(), focus: zoom.focus };
    const done = setTimeout(() => enterRef.current(zoom.id), ZOOM_MS);
    return () => clearTimeout(done);
  }, [zoom]);

  const enter = (id: number) => {
    if (zoom) return;
    if (reducedMotion) {
      onEnterCategory(id);
      return;
    }
    const b = layout.boughs.find((x) => x.categoryId === id);
    setHot(null);
    setZoom({ id, focus: b?.focus ?? { x: 0, y: 0 } });
  };

  const local = (e: { clientX: number; clientY: number }): Pt => {
    const r = canvas.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  const setHoverTo = (h: Hover) => {
    const same = sameHover(hoverRef.current, h);
    hoverRef.current = h;
    if (same) {
      if (h && tipRef.current) {
        tipRef.current.style.left = `${h.x + 14}px`;
        tipRef.current.style.top = `${h.y + 14}px`;
      }
      return;
    }
    setHover(h);
    setHot(h?.kind === "bough" ? h.categoryId : null);
    redraw.current();
  };

  const onPointerMove = (e: React.PointerEvent) => {
    if (zoom) return;
    const p = local(e);
    const d = drag.current;
    if (d) {
      if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > DRAG_PX) d.moved = true;
      if (d.moved) {
        applyView({ ...view.current, tx: d.tx + (e.clientX - d.x), ty: d.ty + (e.clientY - d.y) });
        return;
      }
    }
    setHoverTo(findHit(layout, view.current, p));
  };

  const onPointerUp = (e: React.PointerEvent) => {
    const d = drag.current;
    drag.current = null;
    if (!d || d.moved || zoom) return;
    const hit = findHit(layout, view.current, local(e));
    if (hit?.kind === "node") onSelectCommit(hit.commit);
    else if (hit?.kind === "branch") onSelectDocument(hit.branch.documentId);
    else if (hit?.kind === "bough") enter(hit.categoryId);
  };

  // 휠은 확대·축소에 쓴다. React 의 휠 처리는 passive 라 페이지가 같이 스크롤되므로, 직접 막을 수 있는 리스너를 단다.
  const wheelRef = useRef<(e: WheelEvent) => void>(() => {});
  wheelRef.current = (e: WheelEvent) => {
    e.preventDefault();
    if (zoom) return;
    const p = local(e);
    applyView(zoomAt(view.current, Math.exp(-e.deltaY * 0.0015), p.x, p.y));
  };
  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const on = (e: WheelEvent) => wheelRef.current(e);
    el.addEventListener("wheel", on, { passive: false });
    return () => el.removeEventListener("wheel", on);
  }, []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "+" || e.key === "=") zoomBy(1.25);
    else if (e.key === "-") zoomBy(0.8);
    else if (e.key === "0") reset();
  };

  const tip =
    hover?.kind === "node"
      ? `${hover.commit.document_title}: ${commitSentence(t, hover.commit)}${hover.commit.note ? ` · ${hover.commit.note}` : ""}`
      : hover?.kind === "branch"
        ? hover.branch.title
        : null;

  // 곁가지마다 진짜 버튼(이름표 자리, 최소 24px)
  const v = view.current;
  // 이름표가 숨었으면(자리가 모자람) 버튼은 24px 로 줄여 구슬 자리(마지막 단계 곁가지면 그 곁가지 선 위, 끝점 근처에서
  // 보이는 이름표와 겹치지 않는 곳)에 둔다. 숨은 버튼을 DOM 앞에 두어 보이는 이름표의 버튼이 언제나 위에 온다
  const spots = screenLabels(layout, v).filter((sp) => sp.label.kind !== "mini");
  const shown = spots.filter((sp) => !sp.hidden).map((sp) => ({ x: sp.x - Math.max(0, 24 - sp.w) / 2, y: sp.y - Math.max(0, 24 - sp.h) / 2, w: Math.max(24, sp.w), h: Math.max(24, sp.h) }));
  const clear = (p: Pt) => !shown.some((b) => p.x - 12 < b.x + b.w && b.x < p.x + 12 && p.y - 12 < b.y + b.h && b.y < p.y + 12);
  const hiddenAt = (categoryId: number): Pt | null => {
    const b = layout.boughs.find((x) => x.categoryId === categoryId);
    if (!b) return null;
    if (b.orb) return toScreen(v, b.orb);
    const pts = b.path.map((q) => toScreen(v, q)).reverse();
    return pts.find(clear) ?? pts[0] ?? null;
  };
  const buttons = [...spots.filter((sp) => sp.hidden), ...spots.filter((sp) => !sp.hidden)];
  const info = new Map(scene.kids.map((k) => [k.id, k]));
  const side = scene.heading < 0 ? "right" : "left";
  return (
    <div ref={wrap} className="ygg-stage" data-testid="ygg-stage">
      <canvas
        ref={canvas}
        className="ygg-canvas"
        data-testid="ygg-canvas"
        data-motion={reducedMotion ? "off" : "on"}
        data-selected-commit={selectedCommit ?? ""}
        data-selected-doc={selectedDoc ?? ""}
        data-nodes={layout.nodeCount}
        data-boughs={layout.boughs.length}
        data-orbs={layout.boughs.filter((b) => b.orb).length}
        data-zooming={zoom ? "true" : "false"}
        tabIndex={0}
        role="img"
        aria-label={t("yggdrasil.tree.label", { name: scene.name, boughs: layout.boughs.length, documents: layout.branches.length, commits: layout.nodeCount })}
        style={{ cursor: hover?.kind === "bough" ? "zoom-in" : undefined }}
        onPointerDown={(e) => {
          canvas.current?.setPointerCapture?.(e.pointerId);
          drag.current = { x: e.clientX, y: e.clientY, tx: view.current.tx, ty: view.current.ty, moved: false };
        }}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerLeave={() => {
          if (!drag.current) setHoverTo(null);
        }}
        onKeyDown={onKeyDown}
      />
      {buttons.map((sp) => {
        const a = sp.label;
        const k = info.get(a.categoryId);
        const at = sp.hidden ? hiddenAt(a.categoryId) : null;
        const w = at ? 24 : Math.max(24, sp.w);
        const h = at ? 24 : Math.max(24, sp.h);
        const p = at ? { x: at.x - 12, y: at.y - 12 } : { x: sp.x - (w - sp.w) / 2, y: sp.y - (h - sp.h) / 2 };
        const name = k?.name ?? a.text;
        const commits = (k?.commits ?? 0).toLocaleString("en-US");
        return (
          <button
            key={a.categoryId}
            type="button"
            className="ygg-ovw-hit"
            data-testid="ygg-bough"
            data-category={a.categoryId}
            data-hidden={sp.hidden ? "true" : "false"}
            style={{ left: p.x, top: p.y, width: w, height: h, pointerEvents: zoom ? "none" : undefined }}
            aria-label={t("yggdrasil.overview.enter", { name, commits })}
            title={`${name} · ${commits}`}
            onMouseEnter={() => !zoom && setHot(a.categoryId)}
            onMouseLeave={() => setHot(null)}
            onFocus={() => !zoom && setHot(a.categoryId)}
            onBlur={() => setHot(null)}
            onClick={() => enter(a.categoryId)}
          />
        );
      })}
      <p className={`ygg-branch-title is-${side}`} data-testid="ygg-branch-title">
        <span className="ygg-branch-name">{scene.name}</span>
        <span className="ygg-branch-count">{scene.commits.toLocaleString("en-US")}</span>
      </p>
      {tip && hover && (
        <div ref={tipRef} role="tooltip" data-testid="ygg-tooltip" className="ygg-tip" style={{ left: hover.x + 14, top: hover.y + 14 }}>
          {tip}
        </div>
      )}
      <div className="ygg-zoom" role="group" aria-label={t("yggdrasil.tree.zoom")}>
        <Button size="icon" variant="secondary" aria-label={t("yggdrasil.tree.zoomIn")} onClick={() => zoomBy(1.25)}>
          <Plus className="size-4" aria-hidden />
        </Button>
        <Button size="icon" variant="secondary" aria-label={t("yggdrasil.tree.zoomOut")} onClick={() => zoomBy(0.8)}>
          <Minus className="size-4" aria-hidden />
        </Button>
        <Button size="sm" variant="secondary" onClick={reset}>
          <RotateCcw className="size-3.5" aria-hidden />
          {t("yggdrasil.tree.reset")}
        </Button>
      </div>
    </div>
  );
}
