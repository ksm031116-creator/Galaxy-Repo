import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Minus, Plus, RotateCcw } from "lucide-react";
import { Button } from "../../components/ui/button";
import type { Commit } from "../../shared/api/types";
import { commitSentence } from "../core/commitText";
import type { LaidBranch, Pt, TreeLayout } from "../core/layout";
import { distToSegment, fitView, placeBoughLabels, toWorld, zoomAt, type LabelSpot, type View } from "../core/view";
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
  /** 가지 색(첫 화면에서 이 가지가 받은 얼음빛 색). 없으면 흰 얼음빛 */
  tint?: [number, number, number];
}

type Hover = { kind: "node"; commit: Commit; x: number; y: number; at: Pt } | { kind: "branch"; branch: LaidBranch; x: number; y: number } | null;

const DRAG_PX = 4;
/** 휠 확대가 이만큼(ms) 멈추면 이름표 자리를 다시 계산한다 */
const SETTLE_MS = 150;

type Rect = { x: number; y: number; w: number; h: number };

const sameHover = (a: Hover, b: Hover) =>
  a === b || (!!a && !!b && (a.kind === "node" && b.kind === "node" ? a.commit.id === b.commit.id : a.kind === "branch" && b.kind === "branch" && a.branch.documentId === b.branch.documentId));

/** 보기 a 에서 놓은 이름표 자리를 보기 b 로 옮긴다(이름표 크기는 그대로). 끄는 동안 다시 계산하지 않고 따라 움직이게 한다 */
function follow(spots: LabelSpot[], a: View, b: View): LabelSpot[] {
  if (a === b || (a.k === b.k && a.tx === b.tx && a.ty === b.ty)) return spots;
  const f = b.k / a.k;
  const mx = (x: number) => (x - a.tx) * f + b.tx;
  const my = (y: number) => (y - a.ty) * f + b.ty;
  return spots.map((s) => ({ ...s, x: mx(s.x), y: my(s.y), ax: mx(s.ax), ay: my(s.ay) }));
}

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
export function TreeCanvas({ layout, selectedDoc, selectedCommit, onSelectCommit, onSelectDocument, reducedMotion, onFps, onEnterCategory, tint }: TreeCanvasProps) {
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
  const tipRef = useRef<HTMLDivElement>(null);
  // 이름표 자리는 이 보기(labelView)와 배치·카드 위치가 바뀔 때만 계산한다. 끄는 동안은 view.current 로 옮기기만 한다
  const [labelView, setLabelView] = useState<View>(view.current);
  const cards = useRef<Rect[]>([]);
  const [cardsKey, setCardsKey] = useState("");
  const settleTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  /** 나무 칸 위에 떠 있는 카드(범례·저장 공간)의 네모(캔버스 기준 화면 px). 이름표가 그 밑에 숨지 않게 한다. 렌더 밖에서 재어 둔다 */
  const measureCards = useCallback(() => {
    const host = wrap.current?.parentElement;
    const c = canvas.current?.getBoundingClientRect();
    const rects: Rect[] =
      host && c
        ? [...host.querySelectorAll<HTMLElement>(".ygg-legend, .ygg-storage")].map((el) => {
            const r = el.getBoundingClientRect();
            return { x: r.left - c.left + r.width / 2, y: r.top - c.top + r.height / 2, w: r.width, h: r.height };
          })
        : [];
    const key = JSON.stringify(rects);
    cards.current = rects;
    setCardsKey(key);
  }, []);

  const state = useMemo(() => ({ selectedDoc, selectedCommit, tint }), [selectedDoc, selectedCommit, tint]);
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
    measureCards();
    setLabelView(view.current);
    dirty.current = true;
    redraw.current();
  }, [measureCards]);

  /** settle=false 면 이름표 자리는 다시 계산하지 않고 옮기기만 한다(끄는 동안·휠 확대 동안) */
  const applyView = (v: View, byUser = true, settle = true) => {
    touched.current = byUser;
    view.current = v;
    dirty.current = true;
    if (settle) setLabelView(v);
    else setTick((n) => n + 1);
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
      setLabelView(view.current); // 이름표 자리도 새 위치로
    }
    dirty.current = true;
    redraw.current();
  }, [layout, state]);

  // 카드(저장 공간 등)는 자료가 온 뒤 나타나므로 배치가 바뀔 때도 다시 잰다
  useEffect(() => {
    measureCards();
  }, [layout, measureCards]);

  useEffect(
    () => () => {
      if (settleTimer.current) clearTimeout(settleTimer.current);
    },
    [],
  );

  const spots = useMemo(() => placeBoughLabels(layout, labelView, cards.current), [layout, labelView, cardsKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const local = (e: { clientX: number; clientY: number }): Pt => {
    const r = canvas.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  const setHoverTo = (h: Hover) => {
    const same = sameHover(hoverRef.current, h);
    hoverRef.current = h;
    if (same) {
      // 가리키는 대상이 같으면 다시 렌더하지 않고 말풍선 자리만 옮긴다
      if (h && tipRef.current) {
        tipRef.current.style.left = `${h.x + 14}px`;
        tipRef.current.style.top = `${h.y + 14}px`;
      }
      return;
    }
    setHover(h);
    redraw.current();
  };

  const onPointerMove = (e: React.PointerEvent) => {
    const p = local(e);
    const d = drag.current;
    if (d) {
      if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > DRAG_PX) d.moved = true;
      if (d.moved) {
        applyView({ ...view.current, tx: d.tx + (e.clientX - d.x), ty: d.ty + (e.clientY - d.y) }, true, false);
        return;
      }
    }
    setHoverTo(findHit(layout, view.current, p));
  };

  const onPointerUp = (e: React.PointerEvent) => {
    const d = drag.current;
    drag.current = null;
    if (d?.moved) setLabelView(view.current); // 손을 떼면 이름표 자리를 다시 계산한다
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
    applyView(zoomAt(view.current, Math.exp(-e.deltaY * 0.0015), p.x, p.y), true, false);
    // 휠이 멈추면 이름표 자리를 한 번 다시 계산한다
    if (settleTimer.current) clearTimeout(settleTimer.current);
    settleTimer.current = setTimeout(() => {
      settleTimer.current = null;
      setLabelView(view.current);
    }, SETTLE_MS);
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

  // 곁가지 이름표: 자기 곁가지 옆(바깥쪽), 다른 이름표·마디·갈림을 피한 자리. 가지에서 멀면 가는 선으로 잇는다
  const shown = follow(spots, labelView, view.current);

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
      <svg className="ygg-label-lines" aria-hidden>
        {shown.map((s, i) =>
          s.line ? <line key={layout.boughs[i].categoryId} x1={s.ax} y1={s.ay} x2={Math.max(s.x - s.w / 2, Math.min(s.ax, s.x + s.w / 2))} y2={Math.max(s.y - s.h / 2, Math.min(s.ay, s.y + s.h / 2))} /> : null,
        )}
      </svg>
      {layout.boughs.map((b, i) => (
        <BoughLabel key={b.categoryId} bough={b} at={shown[i]} onEnter={onEnterCategory} />
      ))}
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

/** 곁가지의 카테고리 이름표(HTML 이라 글자가 또렷하다). 위치(화면 px)는 확대·이동에 따라 바뀐다. 누르면 그 카테고리로 들어간다. */
function BoughLabel({ bough, at, onEnter }: { bough: TreeLayout["boughs"][number]; at: LabelSpot; onEnter?: (categoryId: number) => void }) {
  const { t } = useTranslation();
  // .ygg-label 은 (left, top) 을 아래 가운데로 놓는다(translate -50%, -100%)
  const style = { left: at.x, top: at.y + at.h / 2, maxWidth: at.w };
  if (!onEnter) {
    return (
      <span className="ygg-label" data-testid="ygg-bough-label" title={bough.name} style={style}>
        {bough.name}
      </span>
    );
  }
  return (
    <button
      type="button"
      className="ygg-label is-link"
      data-testid="ygg-bough-label"
      style={style}
      aria-label={t("yggdrasil.tree.enterCategory", { name: bough.name })}
      title={t("yggdrasil.tree.enterCategory", { name: bough.name })}
      onClick={() => onEnter(bough.categoryId)}
    >
      {bough.name}
    </button>
  );
}
