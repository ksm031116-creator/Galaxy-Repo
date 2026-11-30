// 은하 화면(SC 은하). 데이터·상태·배치만 맡고, 그리기는 engine(three.js)이, 계산은 core/ 가 한다.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { createDemoApi, realApi, type DocumentInfo, type GalaxyApi } from "./api";
import { FpsStats } from "./core/fps";
import { maskForCategories, matchMaskFromIds, type HighlightState } from "./core/highlight";
import { buildLegend } from "./core/labels";
import { buildStarModel } from "./core/model";
import { parseGalaxyParams, withQueryParam } from "./core/params";
import { readView, saveView, type GalaxyView } from "./core/viewPref";
import { pathOf } from "./core/tree";
import type { Galaxy, GalaxyLabel } from "./core/types";
import type { EngineCallbacks, GalaxyEngine } from "./engine";
import { isWebGLAvailable, prefersReducedMotion } from "./webgl";
import { FpsMeter, type FpsReading } from "./ui/FpsMeter";
import { Galaxy2D } from "./ui/Galaxy2D";
import { GalaxyCanvas } from "./ui/GalaxyCanvas";
import { Legend } from "./ui/Legend";
import { ListView } from "./ui/ListView";
import { Panel } from "./ui/Panel";
import "./galaxy.css";

export interface GalaxyPageProps {
  /** 시험용 가짜 별 개수. 주지 않으면 주소의 ?demo=N 을 읽는다. 값이 있으면 서버를 부르지 않는다. */
  demo?: number | null;
  /** 처음 검색어. 주지 않으면 주소의 ?q= 를 읽는다. */
  initialQuery?: string;
  /** 문서 열기. 주지 않으면 /documents/{id} 로 이동한다. 라우터가 있으면 navigate 를 넘긴다. */
  onOpenDocument?: (documentId: number) => void;
  /** 문서 열기 링크 주소(기본 /documents/{id}) */
  documentHref?: (documentId: number) => string;
  /** 서버 창구를 바꿔 끼운다(시험용) */
  api?: GalaxyApi;
  /** WebGL 이 있어도 목록 보기로 시작한다 */
  forceList?: boolean;
}

const FPS_WINDOW = 30;

function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState(prefersReducedMotion);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduced;
}

export function GalaxyPage({ demo: demoProp, initialQuery, onOpenDocument, documentHref, api: apiProp, forceList }: GalaxyPageProps) {
  const { t } = useTranslation();
  const params = useMemo(() => parseGalaxyParams(typeof window === "undefined" ? "" : window.location.search), []);
  const demo = demoProp === undefined ? params.demo : demoProp;
  const api = useMemo(() => apiProp ?? (demo ? createDemoApi(demo) : realApi), [apiProp, demo]);
  const reduced = usePrefersReducedMotion();

  const webgl = useMemo(() => isWebGLAvailable(), []);
  const [listMode, setListMode] = useState(!!forceList || (!webgl && readView() !== "2d"));
  const [lostGraphics, setLostGraphics] = useState(false);
  // 3차원 은하 / 2차원 계층 보기. 마지막에 고른 것을 기억한다.
  const [view, setViewState] = useState<GalaxyView>(() => readView());
  const [pendingTick, setPendingTick] = useState(0);
  const setView = (v: GalaxyView) => {
    setViewState(v);
    saveView(v);
    if (v === "2d") setListMode(false);
  };

  const [galaxy, setGalaxy] = useState<Galaxy | null>(null);
  const [load, setLoad] = useState<"loading" | "ready" | "error">("loading");
  const [engine, setEngine] = useState<GalaxyEngine | null>(null);
  const [labels, setLabels] = useState<GalaxyLabel[]>([]);
  const [hover, setHover] = useState<{ i: number; x: number; y: number }>({ i: -1, x: 0, y: 0 });
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [query, setQuery] = useState(initialQuery ?? params.q);
  const [matchIds, setMatchIds] = useState<Set<number> | null>(null);
  const [searchFailed, setSearchFailed] = useState(false);
  const [frameTick, setFrameTick] = useState(0);
  const [focusKey, setFocusKey] = useState<string | null>(null);
  const [hiddenKeys, setHiddenKeys] = useState<ReadonlySet<string>>(new Set());
  const [bloom, setBloom] = useState(false);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [detail, setDetail] = useState<DocumentInfo | null>(null);
  const [detailState, setDetailState] = useState<"idle" | "loading" | "error">("idle");
  const [fps, setFps] = useState<FpsReading>({ now: 0, average: 0, min: 0, samples: 0, meets: false });
  const [gpu, setGpu] = useState("");

  const statsRef = useRef(new FpsStats(FPS_WINDOW));
  const framedTick = useRef(0);
  const frameNext = useRef(!!(initialQuery ?? params.q));
  const reframe = useRef(false);
  const searchSeq = useRef(0);

  const model = useMemo(() => (galaxy ? buildStarModel(galaxy, Date.now()) : null), [galaxy]);
  const modelRef = useRef(model);
  modelRef.current = model;
  const legend = useMemo(() => (galaxy ? buildLegend(galaxy.categories, t("galaxy.legend.other")) : []), [galaxy, t]);

  const selectedIndex = model && selectedId !== null ? (model.idToIndex.get(selectedId) ?? -1) : -1;
  const selectedStar = galaxy && selectedIndex >= 0 ? galaxy.stars[selectedIndex] : null;

  // ---------- 불러오기 ----------
  const loadGalaxy = useCallback(async () => {
    setLoad("loading");
    try {
      setGalaxy(await api.getGalaxy());
      setLoad("ready");
    } catch {
      setLoad("error");
    }
  }, [api]);
  useEffect(() => {
    void loadGalaxy();
  }, [loadGalaxy]);

  // ---------- 엔진에 넣기 ----------
  useEffect(() => {
    if (!engine || !galaxy || !model) return;
    engine.setData(galaxy, model);
    if (reframe.current) {
      reframe.current = false;
      engine.frameAll();
    }
    setGpu(engine.rendererName());
  }, [engine, galaxy, model]);

  const highlight = useMemo<HighlightState>(() => {
    const none = { hover: -1, selected: -1, matchMask: null, focusMask: null, hiddenMask: null };
    if (!model) return none;
    const ids = (key: string | null) => legend.find((e) => e.key === key)?.categoryIds;
    const hiddenIds = new Set<number>();
    hiddenKeys.forEach((k) => ids(k)?.forEach((id) => hiddenIds.add(id)));
    const f = ids(focusKey);
    return {
      hover: hover.i,
      selected: selectedIndex,
      matchMask: matchIds ? matchMaskFromIds(model, matchIds) : null,
      focusMask: f ? maskForCategories(model, f) : null,
      hiddenMask: hiddenIds.size ? maskForCategories(model, hiddenIds) : null,
    };
  }, [model, legend, hover.i, selectedIndex, matchIds, focusKey, hiddenKeys]);
  useEffect(() => {
    if (engine && model) engine.setHighlight(highlight);
  }, [engine, model, highlight]);

  useEffect(() => {
    void engine?.setBloom(bloom);
  }, [engine, bloom]);
  useEffect(() => {
    engine?.setReducedMotion(reduced);
  }, [engine, reduced]);
  useEffect(() => {
    engine?.setContinuous(!!demo);
  }, [engine, demo]);

  // ---------- 검색 ----------
  const runSearch = useCallback(
    async (q: string, frame: boolean) => {
      const seq = ++searchSeq.current;
      const text = q.trim();
      if (!text) {
        setMatchIds(null);
        setSearchFailed(false);
        return;
      }
      try {
        const ids = await api.search(text);
        if (seq !== searchSeq.current) return;
        setMatchIds(new Set(ids));
        setSearchFailed(false);
        if (frame) setFrameTick((n) => n + 1);
      } catch {
        if (seq !== searchSeq.current) return;
        setMatchIds(null);
        setSearchFailed(true);
      }
    },
    [api],
  );
  useEffect(() => {
    const h = setTimeout(() => {
      const frame = frameNext.current;
      frameNext.current = false;
      void runSearch(query, frame);
      if (typeof window !== "undefined") {
        const next = withQueryParam(window.location.search, query.trim());
        if (next !== window.location.search) window.history.replaceState(window.history.state, "", window.location.pathname + next + window.location.hash);
      }
    }, 300);
    return () => clearTimeout(h);
  }, [query, runSearch]);

  // 검색 결과가 오면(Enter 또는 주소의 ?q=) 일치한 별들이 다 보이게 카메라를 맞춘다
  useEffect(() => {
    if (!engine || !model || !matchIds || frameTick === framedTick.current) return;
    framedTick.current = frameTick;
    const idx: number[] = [];
    matchIds.forEach((id) => {
      const i = model.idToIndex.get(id);
      if (i !== undefined) idx.push(i);
    });
    if (idx.length > 0) engine.frameStars(idx);
  }, [engine, model, matchIds, frameTick]);

  // ---------- 선택한 자료의 자세한 내용 ----------
  useEffect(() => {
    if (selectedId === null) {
      setDetail(null);
      setDetailState("idle");
      return;
    }
    let cancelled = false;
    setDetailState("loading");
    api
      .getDocument(selectedId)
      .then((d) => {
        if (cancelled) return;
        setDetail(d);
        setDetailState("idle");
      })
      .catch(() => {
        if (!cancelled) setDetailState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [api, selectedId]);

  // ---------- 엔진 이벤트 ----------
  const callbacks = useMemo<EngineCallbacks>(
    () => ({
      onHover: (i, x, y) => setHover({ i, x, y }),
      onSelect: (i) => {
        const m = modelRef.current;
        if (i >= 0 && m) {
          setSelectedId(m.docIds[i]);
        } else setSelectedId(null);
      },
      onLabels: setLabels,
      onFps: (f) => {
        statsRef.current.add(f);
        const s = statsRef.current;
        setFps({ now: f, average: s.average(), min: s.min(), samples: Math.min(s.size(), FPS_WINDOW), meets: s.meets(modelRef.current?.count ?? 0) });
      },
      onBloomAutoOff: () => {
        setBloom(false);
        setNotice(t("galaxy.controls.bloomAutoOff"));
      },
      onContextLost: () => {
        setLostGraphics(true);
        setListMode(true);
        setEngine(null);
      },
    }),
    [t],
  );

  // 별을 눌렀을 때 카메라를 그쪽으로
  const prevSelected = useRef(-1);
  useEffect(() => {
    if (engine && selectedIndex >= 0 && selectedIndex !== prevSelected.current) engine.focusStar(selectedIndex);
    prevSelected.current = selectedIndex;
  }, [engine, selectedIndex]);

  // ---------- 조작 ----------
  const href = documentHref ?? ((id: number) => `/documents/${id}`);
  const open = (id: number) => (onOpenDocument ? onOpenDocument(id) : window.location.assign(href(id)));

  const relayout = async () => {
    if (!window.confirm(t("galaxy.controls.relayoutConfirm"))) return;
    setBusy(true);
    setNotice(t("galaxy.controls.relayoutRunning"));
    try {
      await api.relayout();
      reframe.current = true;
      await loadGalaxy();
      setNotice("");
    } catch {
      setNotice(t("galaxy.controls.relayoutFailed"));
    } finally {
      setBusy(false);
    }
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    const tag = (e.target as HTMLElement).tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
      if (e.key === "Escape" && tag === "INPUT") (e.target as HTMLElement).blur();
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    switch (e.key) {
      case "ArrowLeft":
        engine?.orbit(-0.12, 0);
        break;
      case "ArrowRight":
        engine?.orbit(0.12, 0);
        break;
      case "ArrowUp":
        engine?.orbit(0, -0.12);
        break;
      case "ArrowDown":
        engine?.orbit(0, 0.12);
        break;
      case "+":
      case "=":
        engine?.zoomBy(0.8);
        break;
      case "-":
        engine?.zoomBy(1.25);
        break;
      case "0":
        engine?.frameAll();
        break;
      case "f":
      case "F":
        if (selectedIndex >= 0) engine?.focusStar(selectedIndex);
        break;
      case "Escape":
        setSelectedId(null);
        break;
      default:
        return;
    }
    e.preventDefault();
  };

  const stats = useMemo(() => {
    let recent = 0;
    let pending = 0;
    if (model) for (let i = 0; i < model.count; i++) (recent += model.recent[i]), (pending += model.pending[i]);
    return {
      total: galaxy?.stars.length ?? 0,
      recent,
      pending,
      byCategory: legend.map((e) => ({ id: e.key, name: e.key === "other" ? t("galaxy.legend.other") : e.name, count: e.count })),
    };
  }, [galaxy, model, legend, t]);

  const hoveredStar = galaxy && hover.i >= 0 ? galaxy.stars[hover.i] : null;
  const hoveredCat = hoveredStar && galaxy ? pathOf(galaxy.categories, hoveredStar.category_id).at(-1) : undefined;
  const path = galaxy && selectedStar ? pathOf(galaxy.categories, selectedStar.category_id) : [];
  const showList = listMode;
  const show2d = !showList && view === "2d";
  const now2d = useMemo(() => Date.now(), [galaxy]); // eslint-disable-line react-hooks/exhaustive-deps
  const categoryIdsOf = (keys: ReadonlySet<string>) => {
    const ids = new Set<number>();
    keys.forEach((k) => legend.find((e) => e.key === k)?.categoryIds.forEach((id) => ids.add(id)));
    return ids;
  };
  const focusIds2d = focusKey ? categoryIdsOf(new Set([focusKey])) : null;
  const flyToPending = () => {
    if (show2d) setPendingTick((n) => n + 1);
    else engine?.framePending();
  };
  const listReason = lostGraphics ? t("galaxy.contextLost") : !webgl ? t("galaxy.noWebgl") : null;

  return (
    <div className="galaxy-page" onKeyDown={onKeyDown}>
      <div className="galaxy-stage">
        {showList ? (
          galaxy && (
            <ListView galaxy={galaxy} matchIds={matchIds} selectedId={selectedId} onSelect={(id) => setSelectedId(id)} />
          )
        ) : show2d ? (
          galaxy && (
            <Galaxy2D
              galaxy={galaxy}
              nowMs={now2d}
              matchIds={matchIds}
              selectedId={selectedId}
              onSelect={setSelectedId}
              focusCategoryIds={focusIds2d}
              hiddenCategoryIds={hiddenKeys.size ? categoryIdsOf(hiddenKeys) : null}
              frameMatchesTick={frameTick}
              pendingTick={pendingTick}
              reducedMotion={reduced}
              label={t("galaxy.view2d.canvasLabel")}
            />
          )
        ) : (
          <>
            <GalaxyCanvas
              continuous={!!demo}
              reducedMotion={reduced}
              callbacks={callbacks}
              label={t("galaxy.canvasLabel")}
              onEngine={setEngine}
            />
            <div className="galaxy-labels" aria-hidden="true">
              {labels.map((l) => (
                <span
                  key={l.key}
                  className={`galaxy-label galaxy-label-${l.kind} depth-${l.depth}${l.selected ? " is-selected" : ""}`}
                  style={{ transform: `translate(${l.x}px, ${l.y}px) translate(-50%, -120%)` }}
                >
                  {l.text}
                </span>
              ))}
            </div>
            {hoveredStar && (
              <div className="galaxy-tooltip" style={{ transform: `translate(${hover.x + 14}px, ${hover.y + 14}px)` }} role="presentation">
                <strong>{hoveredStar.title}</strong>
                <span className="galaxy-badge">{hoveredStar.pending ? t("galaxy.tooltip.pending") : (hoveredCat?.name ?? "")}</span>
                <time dateTime={hoveredStar.created_at}>{hoveredStar.created_at.slice(0, 10)}</time>
              </div>
            )}
          </>
        )}

        {load === "loading" && (
          <div className="galaxy-overlay" role="status">
            <div className="galaxy-loader" aria-hidden="true">
              <i />
              <i />
              <i />
            </div>
            <p>{t("galaxy.loading")}</p>
          </div>
        )}
        {load === "error" && (
          <div className="galaxy-overlay" role="alert">
            <p>{t("galaxy.error")}</p>
            <button type="button" className="galaxy-btn" onClick={() => void loadGalaxy()}>
              {t("galaxy.retry")}
            </button>
          </div>
        )}
        {load === "ready" && galaxy && galaxy.stars.length === 0 && (
          <div className="galaxy-overlay">
            <p>{t("galaxy.empty")}</p>
          </div>
        )}
      </div>

      {listReason && (
        <p className="galaxy-banner" role="status">
          {listReason}
        </p>
      )}
      {notice && (
        <p className="galaxy-notice" role="status">
          {notice}
        </p>
      )}
      {demo && model && (
        <FpsMeter reading={fps} starCount={model.count} renderer={gpu} windowSeconds={FPS_WINDOW} />
      )}

      {galaxy && load === "ready" && (
        <Legend
          entries={legend}
          focusKey={focusKey}
          hidden={hiddenKeys}
          onFocus={setFocusKey}
          onToggleHidden={(k) =>
            setHiddenKeys((prev) => {
              const next = new Set(prev);
              if (!next.delete(k)) next.add(k);
              return next;
            })
          }
        />
      )}

      {stats.pending > 0 && !showList && load === "ready" && (
        <button type="button" className="galaxy-btn galaxy-pending" onClick={flyToPending} title={t("galaxy.pending.help")}>
          {t("galaxy.pending.indicator", { count: stats.pending })}
        </button>
      )}

      <div className="galaxy-controls">
        <div role="group" aria-label={t("galaxy.view2d.switchLabel")} className="galaxy-seg">
          <button type="button" className="galaxy-btn" aria-pressed={!show2d && !showList} disabled={!webgl || lostGraphics} onClick={() => { setView("3d"); setListMode(false); }}>
            {t("galaxy.view2d.view3d")}
          </button>
          <button type="button" className="galaxy-btn" aria-pressed={show2d} onClick={() => setView("2d")}>
            {t("galaxy.view2d.view2d")}
          </button>
        </div>
        {!showList && !show2d && (
          <>
            <button type="button" className="galaxy-btn" onClick={() => engine?.zoomBy(0.8)} aria-label={t("galaxy.controls.zoomIn")}>
              +
            </button>
            <button type="button" className="galaxy-btn" onClick={() => engine?.zoomBy(1.25)} aria-label={t("galaxy.controls.zoomOut")}>
              −
            </button>
            <button type="button" className="galaxy-btn" onClick={() => engine?.frameAll()}>
              {t("galaxy.controls.reset")}
            </button>
            <label className="galaxy-check" title={t("galaxy.controls.bloomHelp")}>
              <input type="checkbox" checked={bloom} onChange={(e) => setBloom(e.target.checked)} />
              {t("galaxy.controls.bloom")}
            </label>
          </>
        )}
        <button type="button" className="galaxy-btn" disabled={busy || load !== "ready"} onClick={() => void relayout()}>
          {t("galaxy.controls.relayout")}
        </button>
        <button
          type="button"
          className="galaxy-btn"
          disabled={(!webgl || lostGraphics) && !show2d}
          onClick={() => setListMode((v) => !v)}
        >
          {showList ? t("galaxy.viewGalaxy") : t("galaxy.viewList")}
        </button>
      </div>

      <Panel
        query={query}
        onQuery={setQuery}
        onSubmitQuery={() => {
          frameNext.current = true;
          void runSearch(query, true);
        }}
        matchCount={matchIds ? matchIds.size : null}
        searchFailed={searchFailed}
        stats={stats}
        star={selectedStar}
        path={path}
        detail={detail}
        detailState={detailState}
        onClose={() => setSelectedId(null)}
        openHref={href}
        onOpen={open}
      />
    </div>
  );
}
