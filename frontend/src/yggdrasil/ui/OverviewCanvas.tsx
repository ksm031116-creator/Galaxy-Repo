// Yggdrasil Diff 첫 화면: 카테고리 나무 한 그루(캔버스) + 카테고리마다 진짜 버튼.
// 가지(구슬·이름표·큰 가지)를 누르면 그쪽으로 짧게 확대한 뒤(약 0.45초) 그 카테고리로 들어간다. 움직임 줄이기면 바로 들어간다.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { YggOverviewCategory } from "../../shared/api/types";
import { BH, hitOverview, layoutOverview, overviewWidth, type MeasureText, type OverviewLabel, type OverviewLayout } from "../core/overviewTree";
import { drawHot, drawOverview } from "./drawOverview";

export interface OverviewCanvasProps {
  categories: YggOverviewCategory[];
  onEnterCategory: (categoryId: number) => void;
  reducedMotion: boolean;
  /** 가지 화면에서 나왔을 때: 방금 있던 맨 위 카테고리. 그 가지 자리를 중심으로 크게 시작해 제자리로 줄어든다(0.3초) */
  arriveFrom?: number | null;
}

/** 확대 움직임 길이(ms) */
export const ZOOM_MS = 450;
const ARRIVE_MS = 300;
const ZOOM_SCALE = 1.6; // 끝에서 2.6배
/** 계산 좌표 폭을 묶는 단위 */
const WIDTH_STEP = 10;

interface View {
  k: number;
  ox: number;
  oy: number;
}

function viewOf(L: OverviewLayout, w: number, h: number): View {
  const k = Math.min(w / L.width, h / L.height);
  // 좁은 칸에서는 나무를 위쪽(길 표시·안내 아래)에 붙여 아래의 저장 공간 카드와 덜 겹치게 한다
  return { k, ox: (w - L.width * k) / 2, oy: Math.min((h - L.height * k) / 2, 76) };
}

const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export function OverviewCanvas({ categories, onEnterCategory, reducedMotion, arriveFrom = null }: OverviewCanvasProps) {
  const { t } = useTranslation();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const cache = useRef<HTMLCanvasElement | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [hot, setHot] = useState<OverviewLabel | null>(null);
  const [zoom, setZoom] = useState<{ id: number; focus: [number, number] } | null>(null);
  const font = useRef("sans-serif");

  const measure = useMemo<MeasureText>(() => {
    let ctx: CanvasRenderingContext2D | null = null;
    return (text, px) => {
      if (!ctx) ctx = document.createElement("canvas").getContext("2d");
      if (!ctx) return 0;
      ctx.font = `500 ${px}px ${font.current}`;
      const m = ctx.measureText(text) as TextMetrics | undefined;
      return m?.width ?? 0;
    };
  }, []);

  const box = size.w > 0 && size.h > 0 ? size : { w: 800, h: 560 };
  // 배치는 계산 좌표의 폭에만 달려 있다. 폭을 10 단위로 묶어, 창 크기를 끄는 동안 폭이 실제로 달라질 때만 다시 계산한다
  const bw = overviewWidth({ width: box.w, height: box.h }, WIDTH_STEP);
  const layout = useMemo(() => layoutOverview(categories, { width: bw, height: BH }, measure), [categories, bw, measure]);
  const view = viewOf(layout, box.w, box.h);
  const info = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);

  // 칸 크기
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const on = () => {
      const r = el.getBoundingClientRect();
      setSize((s) => (Math.round(r.width) === s.w && Math.round(r.height) === s.h ? s : { w: Math.round(r.width), h: Math.round(r.height) }));
    };
    if (canvas.current) font.current = getComputedStyle(canvas.current).fontFamily || "sans-serif";
    on();
    const ro = new ResizeObserver(on);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // 정지 그림을 따로 그려 두고(cache), 마우스 올림·확대는 그 위에 덧그린다
  useEffect(() => {
    const el = canvas.current;
    if (!el || size.w === 0) return;
    const dpr = window.devicePixelRatio || 1;
    el.width = Math.max(1, Math.round(size.w * dpr));
    el.height = Math.max(1, Math.round(size.h * dpr));
    const off = cache.current ?? document.createElement("canvas");
    off.width = el.width;
    off.height = el.height;
    const g = off.getContext("2d");
    if (g) {
      const v = viewOf(layout, size.w, size.h);
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.fillStyle = "#03060a";
      g.fillRect(0, 0, off.width, off.height);
      g.setTransform(dpr * v.k, 0, 0, dpr * v.k, dpr * v.ox, dpr * v.oy);
      drawOverview(g, layout, font.current, { x: -v.ox / v.k, y: -v.oy / v.k, w: size.w / v.k, h: size.h / v.k });
    }
    cache.current = off;
  }, [layout, size]);

  const paint = useCallback(
    (e: number, focus: [number, number] | null, hotLabel: OverviewLabel | null) => {
      const el = canvas.current;
      const ctx = el?.getContext("2d");
      if (!el || !ctx || !cache.current || size.w === 0) return;
      const dpr = window.devicePixelRatio || 1;
      const v = viewOf(layout, size.w, size.h);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#03060a";
      ctx.fillRect(0, 0, el.width, el.height);
      let s = 1;
      let tx = 0;
      let ty = 0;
      if (focus && e > 0) {
        // 누른 곳이 화면 가운데로 오며 커진다
        s = 1 + ZOOM_SCALE * e;
        const fx = v.ox + focus[0] * v.k;
        const fy = v.oy + focus[1] * v.k;
        tx = fx + (size.w / 2 - fx) * e - s * fx;
        ty = fy + (size.h / 2 - fy) * e - s * fy;
        ctx.globalAlpha = 1 - 0.55 * e;
      }
      ctx.setTransform(dpr * s, 0, 0, dpr * s, dpr * tx, dpr * ty);
      ctx.drawImage(cache.current, 0, 0, size.w, size.h);
      if (hotLabel) {
        ctx.setTransform(dpr * s * v.k, 0, 0, dpr * s * v.k, dpr * (tx + s * v.ox), dpr * (ty + s * v.oy));
        drawHot(ctx, layout, hotLabel, font.current);
      }
      ctx.globalAlpha = 1;
    },
    [layout, size],
  );

  // 나오는 움직임: 처음 그릴 수 있게 된 때 한 번만(도중에 자료가 새로 와도 ref 로 그려 처음부터 다시 하지 않는다)
  const [arriving, setArriving] = useState(() => (!reducedMotion && arriveFrom !== null ? arriveFrom : null));
  const ready = size.w > 0;
  useEffect(() => {
    if (!zoom && arriving === null) paint(0, null, hot);
  }, [paint, hot, zoom, arriving]);
  useEffect(() => {
    if (arriving === null || !ready) return;
    const ti = layoutRef.current.tops.findIndex((x) => x.id === arriving);
    if (ti < 0) {
      setArriving(null);
      return;
    }
    const focus = layoutRef.current.tops[ti].focus;
    const start = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / ARRIVE_MS);
      paintRef.current(1 - ease(p), focus, null);
      if (p < 1) raf = requestAnimationFrame(step);
      else setArriving(null);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [arriving, ready]);

  // 확대 움직임: 확대 상태에만 묶는다. 그리기 함수는 ref 로 읽어, 도중에 자료가 새로 와도 처음부터 다시 하지 않는다
  const enterRef = useRef(onEnterCategory);
  enterRef.current = onEnterCategory;
  const paintRef = useRef(paint);
  paintRef.current = paint;
  const layoutRef = useRef(layout);
  layoutRef.current = layout;
  useEffect(() => {
    if (!zoom) return;
    const start = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / ZOOM_MS);
      paintRef.current(ease(p), zoom.focus, null);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    const done = setTimeout(() => enterRef.current(zoom.id), ZOOM_MS);
    return () => {
      cancelAnimationFrame(raf);
      clearTimeout(done);
    };
  }, [zoom]);

  const enter = (a: OverviewLabel) => {
    if (zoom) return;
    if (reducedMotion) {
      onEnterCategory(a.id);
      return;
    }
    const focus: [number, number] = a.kind === "orb" ? [a.anchor.x, a.anchor.y] : layout.tops[a.top].focus;
    setHot(null);
    setZoom({ id: a.id, focus });
  };

  const local = (e: { clientX: number; clientY: number }) => {
    const r = canvas.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left - view.ox) / view.k, y: (e.clientY - r.top - view.oy) / view.k };
  };

  // 키보드·화면 낭독기용 버튼: 맨 위 카테고리, 그 아래 구슬들 순서. 맨 위 카테고리가 스스로 구슬이면 버튼은 하나
  const buttons = useMemo(() => {
    const out: OverviewLabel[] = [];
    layout.tops.forEach((top, ti) => {
      const big = layout.labels.find((a) => a.kind === "top" && a.top === ti);
      if (big) out.push(big);
      layout.orbs
        .filter((o) => o.top === ti && o.id !== top.id)
        .sort((a, b) => a.th - b.th)
        .forEach((o) => {
          const a = layout.labels.find((l) => l.kind === "orb" && l.id === o.id);
          if (a) out.push(a);
        });
    });
    return out;
  }, [layout]);

  const HIT = 24;
  return (
    <div ref={wrap} className="ygg-stage" data-testid="ygg-overview-stage">
      <canvas
        ref={canvas}
        className="ygg-canvas ygg-overview"
        data-testid="ygg-overview"
        data-tops={layout.tops.length}
        data-orbs={layout.orbs.length}
        data-zooming={zoom ? "true" : "false"}
        role="img"
        aria-label={t("yggdrasil.overview.label", { tops: layout.tops.length, orbs: layout.orbs.length })}
        style={{ cursor: hot ? "zoom-in" : "default" }}
        onPointerMove={(e) => {
          if (zoom) return;
          const p = local(e);
          const h = hitOverview(layout, p.x, p.y);
          if (h?.id !== hot?.id || h?.kind !== hot?.kind) setHot(h);
        }}
        onPointerLeave={() => setHot(null)}
        onClick={(e) => {
          const p = local(e);
          const h = hitOverview(layout, p.x, p.y);
          if (h) enter(h);
        }}
      />
      {buttons.map((a) => {
        const c = info.get(a.id);
        const name = c?.name ?? a.text;
        const commits = (c?.commits ?? 0).toLocaleString("en-US");
        const top = layout.tops[a.top];
        const at = !a.hidden
          ? { left: view.ox + a.x * view.k, top: view.oy + a.y * view.k, width: a.w * view.k, height: a.h * view.k }
          : a.kind === "orb"
            ? { left: view.ox + a.anchor.x * view.k - HIT / 2, top: view.oy + a.anchor.y * view.k - HIT / 2, width: HIT, height: HIT }
            : { left: view.ox + (top.bough ? a.anchor.x : top.focus[0]) * view.k - HIT / 2, top: view.oy + (top.bough ? a.anchor.y : top.focus[1]) * view.k - HIT / 2, width: HIT, height: HIT };
        return (
          <button
            key={`${a.kind}-${a.id}`}
            type="button"
            className="ygg-ovw-hit"
            data-category={a.id}
            data-kind={a.kind}
            style={at}
            aria-label={t("yggdrasil.overview.enter", { name, commits })}
            title={`${name} · ${commits}`}
            onMouseEnter={() => !zoom && setHot(a)}
            onMouseLeave={() => setHot(null)}
            onFocus={() => !zoom && setHot(a)}
            onBlur={() => setHot(null)}
            onClick={() => enter(a)}
          />
        );
      })}
      {layout.tops.length === 0 && <p className="absolute inset-0 z-10 grid place-items-center text-sm text-t3">{t("yggdrasil.tree.empty")}</p>}
    </div>
  );
}
