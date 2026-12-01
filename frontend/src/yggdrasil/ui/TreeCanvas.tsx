import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Minus, Plus, RotateCcw } from "lucide-react";
import { Button } from "../../components/ui/button";
import type { Commit } from "../../shared/api/types";
import { commitSentence } from "../core/commitText";
import type { LaidBranch, Pt, TreeLayout } from "../core/layout";
import { distToSegment, fitView, placeLabels, toWorld, zoomAt, type View } from "../core/view";
import { drawFlow, drawHover, drawStatic, nodeWorldSize } from "./drawTree";

export interface TreeCanvasProps {
  layout: TreeLayout;
  selectedDoc: number | null;
  selectedCommit: string | null;
  /** 마디를 눌렀을 때 */
  onSelectCommit: (commit: Commit) => void;
  /** 가지를 눌렀을 때(그 자료의 가장 최근 변경을 고른다) */
  onSelectDocument: (documentId: number) => void;
  reducedMotion: boolean;
  /** 1초마다 초당 프레임 수를 알린다(?demo 시험용) */
  onFps?: (fps: number) => void;
  /** 큰 가지 이름표(카테고리)를 누르면 그 카테고리 안으로 들어간다(FR118) */
  onEnterCategory?: (categoryId: number) => void;
}

type Hover = { kind: "node"; commit: Commit; x: number; y: number; at: Pt } | { kind: "branch"; branch: LaidBranch; x: number; y: number } | null;

const DRAG_PX = 4;
/** 이름표 한 칸의 크기(화면 px). 너비는 .ygg-label 의 최대 너비(넘으면 말줄임), 이 칸끼리 겹치지 않게 비켜 세운다 */
const LABEL_W = 140;
const LABEL_H = 22;

export function findHit(layout: TreeLayout, view: View, screen: Pt): Hover {
  const w = toWorld(view, screen);
  let best: { commit: Commit; at: Pt; d: number } | null = null;
  const reach = nodeWorldSize(7, view.k) + 3 / view.k;
  for (const b of layout.branches) {
    for (const n of b.nodes) {
      const d = Math.hypot(n.x - w.x, n.y - w.y);
      if (d <= reach && (!best || d < best.d)) best = { commit: n.commit, at: { x: n.x, y: n.y }, d };
    }
  }
  if (best) return { kind: "node", commit: best.commit, at: best.at, x: screen.x, y: screen.y };
  let near: { branch: LaidBranch; d: number } | null = null;
  const lim = 6 / view.k;
  for (const b of layout.branches) {
    for (let i = 1; i < b.path.length; i++) {
      const d = distToSegment(w, b.path[i - 1], b.path[i]);
      if (d <= lim && (!near || d < near.d)) near = { branch: b, d };
    }
  }
  return near ? { kind: "branch", branch: near.branch, x: screen.x, y: screen.y } : null;
}

/** 나무 그림(2D 캔버스). 확대·이동은 이 안에서만 다뤄 화면 전체가 다시 그려지지 않게 한다. */
export function TreeCanvas({ layout, selectedDoc, selectedCommit, onSelectCommit, onSelectDocument, reducedMotion, onFps, onEnterCategory }: TreeCanvasProps) {
  const { t } = useTranslation();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const view = useRef<View>({ k: 1, tx: 0, ty: 0 });
  const size = useRef({ w: 0, h: 0 });
  const fitted = useRef(false);
  const touched = useRef(false);
  const cache = useRef<HTMLCanvasElement | null>(null);
  const dirty = useRef(true);
  const hoverRef = useRef<Hover>(null);
  const drag = useRef<{ x: number; y: number; tx: number; ty: number; moved: boolean } | null>(null);
  const [hover, setHover] = useState<Hover>(null);
  const [, setTick] = useState(0);

  const state = useMemo(() => ({ selectedDoc, selectedCommit }), [selectedDoc, selectedCommit]);
  const stateRef = useRef(state);
  stateRef.current = state;
  const layoutRef = useRef(layout);
  layoutRef.current = layout;
  const redraw = useRef<() => void>(() => {});

  const measure = useCallback(() => {
    const el = canvas.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    size.current = { w: Math.round(r.width), h: Math.round(r.height) };
    const dpr = window.devicePixelRatio || 1;
    el.width = Math.max(1, Math.round(r.width * dpr));
    el.height = Math.max(1, Math.round(r.height * dpr));
    // 사용자가 확대·이동하기 전에는 칸 크기가 바뀔 때마다 처음 위치로 다시 맞춘다
    if ((!fitted.current || !touched.current) && r.width > 0) {
      view.current = fitView(layoutRef.current.bounds, r.width, r.height);
      fitted.current = true;
    }
    setTick((n) => n + 1);
    dirty.current = true;
    redraw.current();
  }, []);

  const applyView = (v: View, byUser = true) => {
    touched.current = byUser;
    view.current = v;
    dirty.current = true;
    setTick((n) => n + 1);
    redraw.current();
  };

  const reset = () => applyView(fitView(layout.bounds, size.current.w, size.current.h), false);
  const zoomBy = (f: number) => applyView(zoomAt(view.current, f, size.current.w / 2, size.current.h / 2));

  // 그리기: 정지 그림은 따로 모아 두고(cache), 움직이는 빛과 마우스 올림만 매 프레임 덧그린다.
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
      ctx.drawImage(cache.current, 0, 0);
      if (!reducedMotion) drawFlow(ctx, layoutRef.current, view.current, dpr, now);
      const h0 = hoverRef.current;
      drawHover(ctx, view.current, dpr, h0 && h0.kind === "node" ? h0.at : null);
    };
    redraw.current = () => {
      if (reducedMotion || stopped) requestFrameOnce();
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
      redraw.current = requestFrameOnce;
      requestFrameOnce();
    }
    return () => {
      stopped = true;
      cancelAnimationFrame(raf);
    };
  }, [reducedMotion, onFps]);

  useEffect(() => {
    measure();
    const ro = new ResizeObserver(measure);
    if (wrap.current) ro.observe(wrap.current);
    return () => ro.disconnect();
  }, [measure]);

  // 데이터나 선택이 바뀌면 정지 그림을 다시 만든다(확대·이동은 유지). 다른 카테고리로 들어가 곁가지가 바뀌었으면 처음 위치로 맞춘다
  const boughKey = useRef<string | null>(null);
  useEffect(() => {
    const key = layout.boughs.map((b) => b.categoryId).join(",");
    const entered = boughKey.current !== null && boughKey.current !== key;
    boughKey.current = key;
    if ((!fitted.current || entered) && size.current.w > 0) {
      view.current = fitView(layout.bounds, size.current.w, size.current.h);
      fitted.current = true;
      touched.current = false;
      setTick((n) => n + 1); // 이름표 자리도 새 위치로
    }
    dirty.current = true;
    redraw.current();
  }, [layout, state]);

  const local = (e: { clientX: number; clientY: number }): Pt => {
    const r = canvas.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  const setHoverTo = (h: Hover) => {
    hoverRef.current = h;
    setHover(h);
    redraw.current();
  };

  const onPointerMove = (e: React.PointerEvent) => {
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
    if (!d || d.moved) return;
    const hit = findHit(layout, view.current, local(e));
    if (hit?.kind === "node") onSelectCommit(hit.commit);
    else if (hit?.kind === "branch") onSelectDocument(hit.branch.documentId);
  };

  // 휠은 확대·축소에 쓴다. React 의 휠 처리는 passive 라 페이지가 같이 스크롤되므로, 직접 막을 수 있는 리스너를 단다.
  const wheelRef = useRef<(e: WheelEvent) => void>(() => {});
  wheelRef.current = (e: WheelEvent) => {
    e.preventDefault();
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
        tabIndex={0}
        role="img"
        aria-label={t("yggdrasil.tree.label", { documents: layout.branches.length, commits: layout.nodeCount })}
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
      {(() => {
        // 곁가지 이름표: 곁가지가 처음 갈라지는 곳. 화면에서 서로 겹치면 위로 비켜 선다
        const v = view.current;
        const at = placeLabels(
          layout.boughs.map((b) => ({ x: b.tip.x * v.k + v.tx, y: b.tip.y * v.k + v.ty })),
          LABEL_W,
          LABEL_H,
        );
        return layout.boughs.map((b, i) => <BoughLabel key={b.categoryId} bough={b} at={at[i]} onEnter={onEnterCategory} />);
      })()}
      {tip && hover && (
        <div role="tooltip" data-testid="ygg-tooltip" className="ygg-tip" style={{ left: hover.x + 14, top: hover.y + 14 }}>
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

/** 곁가지의 카테고리 이름표(HTML 이라 글자가 또렷하다). 위치(화면 px)는 확대·이동에 따라 바뀐다. 누르면 그 카테고리로 들어간다. */
function BoughLabel({ bough, at, onEnter }: { bough: TreeLayout["boughs"][number]; at: Pt; onEnter?: (categoryId: number) => void }) {
  const { t } = useTranslation();
  const x = at.x;
  const y = at.y;
  if (!onEnter) {
    return (
      <span className="ygg-label" data-testid="ygg-bough-label" title={bough.name} style={{ left: x, top: y - 10 }}>
        {bough.name}
      </span>
    );
  }
  return (
    <button
      type="button"
      className="ygg-label is-link"
      data-testid="ygg-bough-label"
      style={{ left: x, top: y - 10 }}
      aria-label={t("yggdrasil.tree.enterCategory", { name: bough.name })}
      title={t("yggdrasil.tree.enterCategory", { name: bough.name })}
      onClick={() => onEnter(bough.categoryId)}
    >
      {bough.name}
    </button>
  );
}
