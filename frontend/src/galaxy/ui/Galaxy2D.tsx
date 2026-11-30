// 2차원 계층 보기(FR44). 카테고리는 중첩된 원, 자료는 그 안의 점이다. SVG 로 그리고 배치는 core/pack.ts 가 계산한다.
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { DIM_OTHER_CATEGORY, DIM_SEARCH } from "../core/highlight";
import { allDots, commonAncestorKey, findNode, packGalaxy, pathTo, viewBoxFor, type PackNode, type ViewBox } from "../core/pack";
import { colorForIndex, PENDING_COLOR } from "../core/palette";
import type { Galaxy } from "../core/types";

interface Props {
  galaxy: Galaxy;
  /** 최신성(밝기·크기)을 계산하는 기준 시각 */
  nowMs: number;
  matchIds: ReadonlySet<number> | null;
  selectedId: number | null;
  onSelect: (documentId: number | null) => void;
  /** 범례에서 강조한 카테고리 번호들(나머지는 어두워진다) */
  focusCategoryIds?: ReadonlySet<number> | null;
  /** 범례에서 숨긴 카테고리 번호들 */
  hiddenCategoryIds?: ReadonlySet<number> | null;
  /** 값이 커지면 검색 결과가 모두 보이는 카테고리로 확대한다(Enter 를 눌렀을 때) */
  frameMatchesTick?: number;
  /** 값이 바뀌면 "처리 중" 묶음으로 확대한다 */
  pendingTick?: number;
  reducedMotion: boolean;
  label: string;
}

const MIN_DOT_PX = 0.7;
const MIN_CIRCLE_PX = 3;
const LABEL_MIN_PX = 46;

function useAnimatedViewBox(target: ViewBox, reduced: boolean): ViewBox {
  const [vb, setVb] = useState(target);
  const current = useRef(target);
  current.current = vb;
  useEffect(() => {
    if (reduced || typeof requestAnimationFrame !== "function") {
      setVb(target);
      return;
    }
    const from = current.current;
    const start = performance.now();
    const DURATION = 420;
    let id = 0;
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / DURATION);
      const e = 1 - Math.pow(1 - p, 3);
      setVb({ x: from.x + (target.x - from.x) * e, y: from.y + (target.y - from.y) * e, w: from.w + (target.w - from.w) * e, h: from.h + (target.h - from.h) * e });
      if (p < 1) id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [target.x, target.y, target.w, target.h, reduced]); // eslint-disable-line react-hooks/exhaustive-deps
  return vb;
}

interface DrawCtx {
  vb: ViewBox;
  scale: number; // 화면 픽셀 / 월드 길이
  focusKey: string;
  matchIds: ReadonlySet<number> | null;
  selectedId: number | null;
  focusIds: ReadonlySet<number> | null;
  hiddenIds: ReadonlySet<number> | null;
  onFocus: (key: string) => void;
  onSelect: (id: number | null) => void;
  pendingText: string;
  describe: (name: string, count: number) => string;
}

function inView(n: PackNode, vb: ViewBox): boolean {
  return n.x + n.r >= vb.x && n.x - n.r <= vb.x + vb.w && n.y + n.r >= vb.y && n.y - n.r <= vb.y + vb.h;
}

function countDots(n: PackNode): number {
  let c = 0;
  for (const k of n.children) c += k.kind === "star" ? 1 : countDots(k);
  return c;
}

function Dot({ n, ctx }: { n: PackNode; ctx: DrawCtx }) {
  const s = n.star!;
  const hidden = ctx.hiddenIds?.has(s.categoryId);
  if (hidden) return null;
  const matched = ctx.matchIds ? ctx.matchIds.has(n.id) : false;
  const selected = ctx.selectedId === n.id;
  // 밝기 규칙은 3차원과 같다: 검색 일치는 가장 밝게, 나머지는 어둡게, 범례 강조 밖은 어둡게
  let opacity = s.brightness;
  if (ctx.focusIds && !ctx.focusIds.has(s.categoryId)) opacity *= DIM_OTHER_CATEGORY;
  if (ctx.matchIds) opacity = matched ? 1 : DIM_SEARCH;
  const r = n.r * (matched ? 1.4 : 1);
  return (
    <g>
      <circle
        data-testid="dot"
        data-doc={n.id}
        data-matched={matched || undefined}
        role="button"
        tabIndex={-1}
        aria-label={n.name}
        aria-pressed={selected}
        cx={n.x}
        cy={n.y}
        r={r}
        fill={s.pending ? "none" : s.color}
        stroke={s.pending ? PENDING_COLOR : matched || selected ? "#fff" : "none"}
        strokeWidth={s.pending ? n.r * 0.3 : n.r * 0.25}
        opacity={opacity}
        style={{ cursor: "pointer" }}
        onClick={(e) => {
          e.stopPropagation();
          ctx.onSelect(n.id);
        }}
      >
        <title>{n.name}</title>
      </circle>
      {selected && <circle cx={n.x} cy={n.y} r={r * 1.9} fill="none" stroke="#fff" strokeWidth={n.r * 0.2} pointerEvents="none" />}
    </g>
  );
}

const Category = memo(function Category({ n, ctx }: { n: PackNode; ctx: DrawCtx }) {
  if (!inView(n, ctx.vb)) return null;
  const px = n.r * ctx.scale;
  const color = n.kind === "pending" || n.colorIndex === null ? PENDING_COLOR : colorForIndex(n.colorIndex);
  const focused = n.key === ctx.focusKey;
  const dim = ctx.focusIds && n.kind === "category" && !ctx.focusIds.has(n.id) && !hasFocusedDescendant(n, ctx.focusIds);
  const name = n.kind === "pending" ? ctx.pendingText : n.name;
  const fontSize = Math.min(n.r * 0.16, 15 / ctx.scale);
  const showLabel = px >= LABEL_MIN_PX && !!name;
  const tooSmall = px < MIN_CIRCLE_PX;
  const count = countDots(n);
  return (
    <g opacity={dim ? DIM_OTHER_CATEGORY : 1}>
      <circle
        data-testid="category"
        data-key={n.key}
        role="button"
        tabIndex={0}
        aria-label={ctx.describe(name, count)}
        cx={n.x}
        cy={n.y}
        r={n.r}
        fill={color}
        fillOpacity={tooSmall ? 0.5 : 0.06 + Math.max(0, n.depth) * 0.02}
        stroke={color}
        strokeOpacity={focused ? 0.15 : 0.55}
        strokeWidth={Math.max(1.2 / ctx.scale, 0.01)}
        strokeDasharray={n.kind === "pending" ? `${6 / ctx.scale} ${4 / ctx.scale}` : undefined}
        style={{ cursor: focused ? "default" : "zoom-in", outlineOffset: 2 }}
        onClick={(e) => {
          e.stopPropagation();
          if (!focused) ctx.onFocus(n.key);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            e.stopPropagation();
            ctx.onFocus(n.key);
          }
        }}
      />
      {!tooSmall &&
        n.children.map((c) =>
          c.kind === "star" ? (
            px * (c.r / n.r) >= MIN_DOT_PX && inView(c, ctx.vb) ? <Dot key={c.key} n={c} ctx={ctx} /> : null
          ) : (
            <Category key={c.key} n={c} ctx={ctx} />
          ),
        )}
      {showLabel && (
        <text
          x={n.x}
          y={n.y - n.r + fontSize * 1.25}
          textAnchor="middle"
          fontSize={fontSize}
          fill="#ecedf4"
          stroke="#000"
          strokeWidth={fontSize * 0.18}
          paintOrder="stroke"
          pointerEvents="none"
        >
          {name}
        </text>
      )}
    </g>
  );
});

function hasFocusedDescendant(n: PackNode, ids: ReadonlySet<number>): boolean {
  return n.children.some((c) => (c.kind === "category" ? ids.has(c.id) || hasFocusedDescendant(c, ids) : false));
}

export function Galaxy2D({ galaxy, nowMs, matchIds, selectedId, onSelect, focusCategoryIds, hiddenCategoryIds, frameMatchesTick = 0, pendingTick = 0, reducedMotion, label }: Props) {
  const { t } = useTranslation();
  const root = useMemo(() => packGalaxy(galaxy, nowMs), [galaxy, nowMs]);
  const [focusKey, setFocusKey] = useState("root");
  const host = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 800, h: 500 });

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const read = () => {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) setSize({ w: r.width, h: r.height });
    };
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // 다시 받아 온 자료에 없는 카테고리를 보고 있었다면 처음으로
  const focusNode = findNode(root, focusKey) ?? root;
  useEffect(() => {
    if (focusNode.key !== focusKey) setFocusKey("root");
  }, [focusNode.key, focusKey]);

  const matchDotKeys = useMemo(() => (matchIds ? allDots(root).filter((d) => matchIds.has(d.id)).map((d) => d.key) : []), [root, matchIds]);
  const lastFrame = useRef(frameMatchesTick);
  useEffect(() => {
    if (frameMatchesTick === lastFrame.current) return;
    lastFrame.current = frameMatchesTick;
    if (matchDotKeys.length > 0) setFocusKey(commonAncestorKey(root, matchDotKeys));
  }, [frameMatchesTick, matchDotKeys, root]);
  const lastPending = useRef(pendingTick);
  useEffect(() => {
    if (pendingTick === lastPending.current) return;
    lastPending.current = pendingTick;
    if (findNode(root, "pending")) setFocusKey("pending");
  }, [pendingTick, root]);

  const target = useMemo(() => viewBoxFor(focusNode, size.w / size.h), [focusNode, size]);
  const vb = useAnimatedViewBox(target, reducedMotion);
  const trail = pathTo(root, focusNode.key);
  const parent = trail.length >= 2 ? trail[trail.length - 2] : null;

  const ctx: DrawCtx = {
    vb,
    scale: size.h / vb.h,
    focusKey: focusNode.key,
    matchIds,
    selectedId,
    focusIds: focusCategoryIds ?? null,
    hiddenIds: hiddenCategoryIds ?? null,
    onFocus: setFocusKey,
    onSelect,
    pendingText: t("galaxy.view2d.pending"),
    describe: (name, count) => t("galaxy.view2d.categoryLabel", { name, count }),
  };

  const nameOf = (n: PackNode) => (n.kind === "root" ? t("galaxy.view2d.all") : n.kind === "pending" ? t("galaxy.view2d.pending") : n.name);

  return (
    <div className="galaxy-2d" ref={host} data-testid="galaxy-2d" data-focus={focusNode.key}>
      <svg
        role="group"
        aria-label={label}
        viewBox={`${vb.x} ${vb.y} ${vb.w} ${vb.h}`}
        width="100%"
        height="100%"
        onClick={() => {
          // 빈 곳을 누르면 한 단계 위로
          if (parent) setFocusKey(parent.key);
        }}
      >
        {root.children.map((c) => (c.kind === "star" ? null : <Category key={c.key} n={c} ctx={ctx} />))}
      </svg>
      <nav className="galaxy-2d-trail" aria-label={t("galaxy.view2d.trail")}>
        {trail.map((n, i) => (
          <span key={n.key}>
            {i > 0 && <span aria-hidden="true"> › </span>}
            {i < trail.length - 1 ? (
              <button type="button" className="galaxy-btn" onClick={() => setFocusKey(n.key)}>
                {nameOf(n)}
              </button>
            ) : (
              <strong aria-current="location">{nameOf(n)}</strong>
            )}
          </span>
        ))}
        {parent && (
          <button type="button" className="galaxy-btn" onClick={() => setFocusKey(parent.key)}>
            {t("galaxy.view2d.up")}
          </button>
        )}
      </nav>
      <p className="galaxy-2d-hint" aria-hidden="true">
        {t("galaxy.view2d.hint")}
      </p>
    </div>
  );
}
