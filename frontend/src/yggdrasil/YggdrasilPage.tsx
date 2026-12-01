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
import { categoryOptions, topColorIndex } from "./core/categoryOptions";
import { createDemoMethods } from "./core/demo";
import { layoutTree } from "./core/layout";
import { ICE_COLORS } from "./core/overviewTree";
import { treeQuery } from "./core/treeQuery";
import { DiffPanel } from "./ui/DiffPanel";
import { Legend } from "./ui/Legend";
import { LogList, type LogFilters } from "./ui/LogList";
import { OverviewCanvas } from "./ui/OverviewCanvas";
import { StorageCard } from "./ui/StorageCard";
import { TreeCanvas } from "./ui/TreeCanvas";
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
  const tree = useLoad(() => api.getYggTree(treeQuery(categoryId)), [api, refresh, categoryId]);
  const categoryList = useLoad(() => api.listCategories(), [api, refresh]);
  // 첫 화면(카테고리를 고르지 않았을 때)은 카테고리 나무 한 그루. 변경 이력 나무(tree)를 기다리지 않는다
  const atTop = categoryId === null;
  const overview = useLoad(() => (atTop ? api.getYggOverview() : Promise.resolve(null)), [api, refresh, atTop]);
  const overviewCats = useMemo(() => overview.data?.categories.filter((c) => c.documents > 0) ?? null, [overview.data]);
  const changeFilters = (f: LogFilters) => {
    setRestFilters((cur) => (cur.documentId === f.documentId && cur.actor === f.actor ? cur : { documentId: f.documentId, actor: f.actor }));
    if (f.categoryId === categoryId) return;
    const p = new URLSearchParams(params);
    if (f.categoryId !== null) p.set("category", String(f.categoryId));
    else p.delete("category");
    setParams(p); // 들어가기·나오기는 기록에 쌓아 뒤로 가기로 돌아올 수 있게 한다
  };
  // 첫 화면은 변경 나무를 그리지 않으므로 무거운 배치(layoutTree)를 하지 않는다
  const layout = useMemo(() => (tree.data && !atTop ? layoutTree(tree.data) : null), [tree.data, atTop]);
  // 확대 화면의 가지 색: 첫 화면에서 그 가지(고른 카테고리의 맨 위 조상)가 받은 얼음빛 색
  const tint = useMemo(() => {
    const idx = topColorIndex(categoryList.data?.items ?? [], categoryId);
    return idx === null ? undefined : ICE_COLORS[((idx % ICE_COLORS.length) + ICE_COLORS.length) % ICE_COLORS.length];
  }, [categoryList.data, categoryId]);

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

  // ?doc= 만 있으면 그 자료의 가장 최근 변경을 고른다
  useEffect(() => {
    if (docId !== null && !commitId && tree.data) {
      const head = headOf(docId);
      if (head) select(docId, head);
    }
  }, [docId, commitId, tree.data, headOf, select]);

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

  const docs = useMemo(() => (tree.data ? tree.data.branches.flatMap((b) => b.documents.map((d) => ({ id: d.document.id, title: d.document.title }))) : []), [tree.data]);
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
                    <OverviewCanvas categories={overviewCats} onEnterCategory={enterFromOverview} reducedMotion={reduced} />
                    <p className="ygg-overview-hint">{t("yggdrasil.overview.hint")}</p>
                  </>
                )}
              </>
            ) : (
              <>
            {!!tree.error && !tree.data && (
              <p role="alert" className="absolute inset-x-0 top-4 z-10 text-center text-sm text-danger">
                {t(errorKey(codeOf(tree.error)))}
              </p>
            )}
            {tree.loading && !tree.data && <p className="absolute inset-0 grid place-items-center text-sm text-t3">{t("common.loading")}</p>}
            {layout && tree.data && layout.branches.length === 0 && (
              <p className="absolute inset-0 z-10 grid place-items-center text-sm text-t3">{t("yggdrasil.tree.empty")}</p>
            )}
            {layout && (
              <TreeCanvas
                layout={layout}
                selectedDoc={docId}
                selectedCommit={commitId}
                onSelectCommit={pick}
                onSelectDocument={(id) => select(id, headOf(id))}
                reducedMotion={reduced}
                onFps={demo ? setFps : undefined}
                onEnterCategory={(id) => enter(id)}
                tint={tint}
              />
            )}
            <Legend />
              </>
            )}
            {tree.data && <StorageCard storage={tree.data.storage} />}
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
