// Yggdrasil Diff 화면: 나무(그림) + 변경 목록 + 차이 칸. 선택(자료·변경)은 이 화면 하나가 쥐고 주소(?doc=&commit=)와 맞춘다.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Info } from "lucide-react";
import { CategoryTrail, trailOf } from "../components/category-trail";
import { ApiProvider, useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { httpApi } from "../shared/api/http";
import { useLoad } from "../shared/hooks";
import type { Api, Commit } from "../shared/api/types";
import { branchScene, sceneQuery } from "./core/branchScene";
import { categoryOptions } from "./core/categoryOptions";
import { createDemoMethods } from "./core/demo";
import { ICE_COLORS } from "./core/overviewTree";
import { treeQuery } from "./core/treeQuery";
import { DiffPanel } from "./ui/DiffPanel";
import { Legend } from "./ui/Legend";
import { LogList, type LogFilters } from "./ui/LogList";
import { OverviewCanvas } from "./ui/OverviewCanvas";
import { StorageCard } from "./ui/StorageCard";
import { TreeCanvas, type Arrival } from "./ui/TreeCanvas";
import "./yggdrasil.css";

function useReducedMotion(): boolean {
  const get = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const [reduced, setReduced] = useState(get);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduced;
}

const PAGE = 50;

/** 주소 ?demo=N 이면 가짜 나무(성능 시험), 아니면 서버 */
export function YggdrasilPage() {
  const [params] = useSearchParams();
  const demoN = Number(params.get("demo"));
  const demo = Number.isInteger(demoN) && demoN > 0 ? Math.min(demoN, 200) : null;
  const demoApi = useMemo<Api | null>(() => (demo ? ({ ...httpApi, ...createDemoMethods(demo) } as Api) : null), [demo]);
  const page = <YggdrasilBody demo={demo} />;
  return demoApi ? <ApiProvider api={demoApi}>{page}</ApiProvider> : page;
}

function YggdrasilBody({ demo }: { demo: number | null }) {
  const { t } = useTranslation();
  const api = useApi();
  const [params, setParams] = useSearchParams();
  const reduced = useReducedMotion();
  const [docId, setDocId] = useState<number | null>(() => (params.get("doc") ? Number(params.get("doc")) : null));
  const [commitId, setCommitId] = useState<string | null>(() => params.get("commit"));
  const [refresh, setRefresh] = useState(0);
  const [fps, setFps] = useState<number | null>(null);

  // 카테고리 고르기는 목록과 나무에 함께 쓰이고 주소(?category=)에 남는다. 주소에서 바로 읽어 뒤로·앞으로 가기를 따라간다
  const catParam = Number(params.get("category"));
  const categoryId = Number.isInteger(catParam) && catParam > 0 ? catParam : null;
  const [restFilters, setRestFilters] = useState<Omit<LogFilters, "categoryId">>({ documentId: null, actor: null });
  const filters = useMemo<LogFilters>(() => ({ ...restFilters, categoryId }), [restFilters, categoryId]);
  const categoryList = useLoad(() => api.listCategories(), [api, refresh]);
  // 첫 화면(카테고리를 고르지 않았을 때)은 카테고리 나무 한 그루. 가지 화면도 카테고리 구조(곁가지·방향)를 이 자료에서 얻으므로
  // ?category= 로 바로 열어도 받는다
  const atTop = categoryId === null;
  const overview = useLoad(() => api.getYggOverview(), [api, refresh]);
  const overviewCats = useMemo(() => overview.data?.categories.filter((c) => c.documents > 0) ?? null, [overview.data]);
  const scene = useMemo(() => (overview.data && categoryId !== null ? branchScene(overview.data.categories, categoryId) : null), [overview.data, categoryId]);
  // 그릴 자료: 첫 화면은 저장 공간 카드·목록용 나무, 가지 화면은 X 와 마지막 단계 곁가지에 바로 든 자료(없으면 청하지 않는다)
  const query = atTop ? treeQuery() : scene ? sceneQuery(scene) : null;
  const queryKey = atTop ? "top" : scene ? JSON.stringify(query) : "wait";
  const treeLoad = useLoad(() => (query ? api.getYggTree(query).then((data) => ({ key: queryKey, data })) : Promise.resolve(null)), [api, refresh, queryKey]);
  // 다른 카테고리의 자료가 남아 있으면 쓰지 않는다(새 자료를 기다린다)
  const treeData = treeLoad.data && treeLoad.data.key === queryKey ? treeLoad.data.data : null;
  const tree = { data: treeData, error: treeLoad.error, loading: treeLoad.loading };
  const treeReady = !!scene && (query === null || !!treeData);
  const changeFilters = (f: LogFilters) => {
    setRestFilters((cur) => (cur.documentId === f.documentId && cur.actor === f.actor ? cur : { documentId: f.documentId, actor: f.actor }));
    if (f.categoryId === categoryId) return;
    const p = new URLSearchParams(params);
    if (f.categoryId !== null) p.set("category", String(f.categoryId));
    else p.delete("category");
    setParams(p); // 들어가기·나오기는 기록에 쌓아 뒤로 가기로 돌아올 수 있게 한다
  };
  // 가지 화면의 색: 첫 화면에서 그 가지(고른 카테고리의 맨 위 조상)가 받은 얼음빛 색
  const tint = scene ? ICE_COLORS[((scene.colorIndex % ICE_COLORS.length) + ICE_COLORS.length) % ICE_COLORS.length] : ICE_COLORS[0];
  // 화면 전환 움직임: 더 안쪽으로 들어왔으면 in, 위 단계로 나왔으면 방금 있던 가지(새 화면의 곁가지)를 중심으로 out
  const lastPath = useRef<number[]>([]);
  const arrival = useMemo<Arrival>(() => {
    const prev = lastPath.current;
    if (categoryId === null) return prev.length ? { kind: "out", from: prev[0] } : null;
    const i = prev.indexOf(categoryId);
    return i >= 0 && i < prev.length - 1 ? { kind: "out", from: prev[i + 1] } : { kind: "in" };
  }, [categoryId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (scene) lastPath.current = scene.path;
    else if (categoryId === null) lastPath.current = [];
  }, [scene, categoryId]);

  // ---- 목록(페이지 단위) ----
  const [items, setItems] = useState<Commit[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [logLoading, setLogLoading] = useState(true);
  const [moreLoading, setMoreLoading] = useState(false);
  const [logError, setLogError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    setLogLoading(true);
    api
      .getYggLog({ document_id: filters.documentId ?? undefined, category_id: filters.categoryId ?? undefined, actor: filters.actor ?? undefined, limit: PAGE })
      .then((r) => {
        if (!alive) return;
        setItems(r.items);
        setNext(r.next_cursor);
        setLogError(null);
      })
      .catch((e) => alive && setLogError(t(errorKey(codeOf(e)))))
      .finally(() => alive && setLogLoading(false));
    return () => {
      alive = false;
    };
  }, [api, filters, refresh, t]);

  const loadMore = async () => {
    if (!next) return;
    setMoreLoading(true);
    try {
      const r = await api.getYggLog({ document_id: filters.documentId ?? undefined, category_id: filters.categoryId ?? undefined, actor: filters.actor ?? undefined, limit: PAGE, cursor: next });
      setItems((cur) => [...cur, ...r.items]);
      setNext(r.next_cursor);
    } catch (e) {
      setLogError(t(errorKey(codeOf(e))));
    } finally {
      setMoreLoading(false);
    }
  };

  // ---- 선택 ----
  const select = useCallback(
    (doc: number | null, commit: string | null) => {
      setDocId(doc);
      setCommitId(commit);
      const p = new URLSearchParams(params);
      if (doc !== null) p.set("doc", String(doc));
      else p.delete("doc");
      if (commit) p.set("commit", commit);
      else p.delete("commit");
      setParams(p, { replace: true });
    },
    [params, setParams],
  );
  const pick = (c: Commit) => select(c.document_id, c.id);

  // 자료의 가장 최근 변경: 나무 자료에서 바로 찾는다(변경은 오래된 것부터)
  const headOf = useCallback(
    (id: number): string | null => {
      for (const b of tree.data?.branches ?? []) {
        const d = b.documents.find((x) => x.document.id === id);
        if (d) return d.commits.length ? d.commits[d.commits.length - 1].id : null;
      }
      return null;
    },
    [tree.data],
  );

  // ?doc= 만 있으면 그 자료의 가장 최근 변경을 고른다. 나무 자료에 없으면(이 화면에 그려지지 않는 자료) 서버에 묻는다
  const treeSettled = query === null || !!treeData || !!tree.error;
  useEffect(() => {
    if (docId === null || commitId || !treeSettled) return;
    const head = headOf(docId);
    if (head) {
      select(docId, head);
      return;
    }
    let alive = true;
    api
      .getYggLog({ document_id: docId, limit: 1 })
      .then((r) => {
        if (alive && r.items[0]) select(docId, r.items[0].id);
      })
      .catch(() => {
        /* 고르지 못하면 고르기 안내를 그대로 둔다 */
      });
    return () => {
      alive = false;
    };
  }, [api, docId, commitId, treeSettled, headOf, select]);

  const onRestored = async () => {
    setRefresh((n) => n + 1);
    if (docId === null) return;
    try {
      const r = await api.getYggLog({ document_id: docId, limit: 1 });
      if (r.items[0]) select(docId, r.items[0].id);
    } catch {
      /* 선택은 그대로 둔다 */
    }
  };

  // 자료 고르기: 지금 불러온 변경 목록에 나온 자료 + 나무 자료(중복 없이). 가지 화면의 나무 자료는 X 와 마지막 단계 곁가지에
  // 바로 든 자료뿐이라 목록(카테고리 아래 전체)과 어긋나기 때문이다. 고른 자료는 목록에서 빠져도 이름을 기억해 남긴다
  const docTitles = useRef(new Map<number, string>());
  const docs = useMemo(() => {
    const out = new Map<number, string>();
    for (const c of items) out.set(c.document_id, c.document_title);
    for (const b of tree.data?.branches ?? []) for (const d of b.documents) out.set(d.document.id, d.document.title);
    for (const [id, title] of out) docTitles.current.set(id, title);
    const chosen = restFilters.documentId;
    if (chosen !== null && !out.has(chosen)) out.set(chosen, docTitles.current.get(chosen) ?? String(chosen));
    return [...out].map(([id, title]) => ({ id, title }));
  }, [items, tree.data, restFilters.documentId]);
  const cats = useMemo(() => {
    if (categoryList.data) return categoryOptions(categoryList.data.items);
    return tree.data ? tree.data.branches.map((b) => ({ id: b.category.id, name: b.category.name })) : []; // 카테고리 목록을 못 받았을 때
  }, [categoryList.data, tree.data]);
  const partial = !!tree.data && tree.data.shown_documents < tree.data.total_documents;
  // 들어가기(FR118): 큰 가지 이름표와 길 표시는 카테고리 고르기(select)와 같은 상태를 바꾼다
  const enter = (id: number | null) => changeFilters({ ...filters, categoryId: id });
  // 첫 화면의 가지 버튼(키보드 포커스)에서 들어가면 버튼이 사라져 포커스가 body 로 떨어지므로, 들어간 뒤 길 표시의 지금 위치로 옮긴다
  const treebox = useRef<HTMLDivElement>(null);
  const focusTrail = useRef(false);
  const enterFromOverview = (id: number) => {
    focusTrail.current = !!(document.activeElement instanceof HTMLElement && document.activeElement.closest(".ygg-ovw-hit"));
    enter(id);
  };
  useEffect(() => {
    if (!focusTrail.current || categoryId === null) return;
    focusTrail.current = false;
    treebox.current?.querySelector<HTMLElement>('.ygg-trail [aria-current="page"]')?.focus();
  }, [categoryId]);
  const trail = useMemo(() => {
    const items = categoryList.data?.items ?? [];
    const known = categoryId === null || items.some((c) => c.id === categoryId);
    if (known) return trailOf(items, categoryId, t("categoryTrail.all"));
    const name = cats.find((c) => c.id === categoryId)?.name ?? String(categoryId); // 카테고리 목록을 못 받았을 때
    return [{ id: null, name: t("categoryTrail.all") }, { id: categoryId, name }];
  }, [categoryList.data, categoryId, cats, t]);

  return (
    <div className="ygg-page" data-testid="ygg-page">
      <header className="mb-3 flex flex-wrap items-baseline gap-3">
        <h1 className="text-xl font-[650] text-t1">{t("nav.yggdrasil")}</h1>
        <p className="text-sm text-t3">{t("yggdrasil.subtitle")}</p>
        {demo && (
          <span data-testid="ygg-demo" className="ml-auto rounded-[var(--radius-xs)] bg-bg3 px-2 py-0.5 font-mono text-xs text-t2">
            {t("yggdrasil.demo", { documents: demo, commits: tree.data?.branches.reduce((n, b) => n + b.documents.reduce((m, d) => m + d.commits.length, 0), 0) ?? 0 })} · {fps === null ? "—" : `${fps} fps`}
          </span>
        )}
      </header>

      {partial && tree.data && !atTop && (
        <p role="status" data-testid="ygg-partial" className="mb-3 flex items-center gap-2 rounded-[var(--radius-sm)] bg-info-soft px-3 py-2 text-[13px] text-info">
          <Info className="size-4 shrink-0" aria-hidden />
          <span>{t("yggdrasil.partial", { shown: tree.data.shown_documents, total: tree.data.total_documents })}</span>
        </p>
      )}

      <div className="ygg-grid">
          <div ref={treebox} className="ygg-treebox">
            <CategoryTrail items={trail} onSelect={enter} className="ygg-trail" />
            {atTop ? (
              <>
                {!!overview.error && !overview.data && (
                  <p role="alert" className="absolute inset-x-0 top-4 z-10 text-center text-sm text-danger">
                    {t(errorKey(codeOf(overview.error)))}
                  </p>
                )}
                {overview.loading && !overview.data && <p className="absolute inset-0 grid place-items-center text-sm text-t3">{t("common.loading")}</p>}
                {overviewCats && overviewCats.length === 0 && (
                  <p className="absolute inset-0 z-10 grid place-items-center text-sm text-t3">{t("yggdrasil.tree.empty")}</p>
                )}
                {overviewCats && overviewCats.length > 0 && (
                  <>
                    <OverviewCanvas categories={overviewCats} onEnterCategory={enterFromOverview} reducedMotion={reduced} arriveFrom={arrival?.kind === "out" ? arrival.from : null} />
                    <p className="ygg-overview-hint">{t("yggdrasil.overview.hint")}</p>
                  </>
                )}
              </>
            ) : (
              <>
            {(() => {
              const err = overview.error ?? (query ? tree.error : null);
              return !!err && !treeReady && (
                <p role="alert" className="absolute inset-x-0 top-4 z-10 text-center text-sm text-danger">
                  {t(errorKey(codeOf(err)))}
                </p>
              );
            })()}
            {!treeReady && (overview.loading || (!!query && !treeData && !tree.error)) && <p className="absolute inset-0 grid place-items-center text-sm text-t3">{t("common.loading")}</p>}
            {overview.data && !scene && <p className="absolute inset-0 z-10 grid place-items-center text-sm text-t3">{t("yggdrasil.tree.empty")}</p>}
            {treeReady && scene && (
              <TreeCanvas
                key={scene.id}
                scene={scene}
                tree={treeData}
                selectedDoc={docId}
                selectedCommit={commitId}
                onSelectCommit={pick}
                onSelectDocument={(id) => select(id, headOf(id))}
                reducedMotion={reduced}
                onFps={demo ? setFps : undefined}
                onEnterCategory={(id) => enter(id)}
                tint={tint}
                arrival={arrival}
              />
            )}
            {/* 마디 범례: 마디가 있는 화면에서만, 가지가 들어오는 구석의 반대쪽 아래 */}
            {scene && query && (
              <div className={scene.heading < 0 ? "ygg-legend-slot" : "ygg-legend-slot is-right"}>
                <Legend />
              </div>
            )}
              </>
            )}
            {/* 저장 공간 카드는 첫 화면에만(가지 화면에서는 가지가 들어오는 구석을 가린다) */}
            {atTop && tree.data && <StorageCard storage={tree.data.storage} />}
          </div>
          <div className="ygg-area-log min-w-0">
          <LogList
            items={items}
            selectedId={commitId}
            onSelect={pick}
            hasMore={next !== null}
            loadingMore={moreLoading}
            onMore={() => void loadMore()}
            loading={logLoading}
            error={logError}
            filters={filters}
            onFilters={changeFilters}
            documents={docs}
            categories={cats}
          />
          </div>
        <aside className="ygg-area-side min-w-0">
          {docId !== null && commitId ? (
            <DiffPanel key={`${docId}-${commitId}`} documentId={docId} commitId={commitId} onRestored={onRestored} />
          ) : (
            <p className="ygg-hint">{t("yggdrasil.diff.pick")}</p>
          )}
        </aside>
      </div>
    </div>
  );
}
