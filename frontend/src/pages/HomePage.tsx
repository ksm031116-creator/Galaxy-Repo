import { useEffect, useMemo, useRef, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Inbox, Search } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";
import { CategoryMarker } from "../components/badges";
import { DocRow, DocRowSkeleton } from "../components/doc-row";
import { AddCard } from "../features/home/AddCard";
import { UploadArea } from "../features/home/UploadArea";
import { useApi } from "../shared/api/context";
import { isUnfinished, useLoad, usePolling } from "../shared/hooks";
import type { Category } from "../shared/api/types";

/** 홈(SC03): 검색, 올리기, 주소·메모 추가, 최근 항목 / 카테고리별 보기 */
export function HomePage() {
  const { t } = useTranslation();
  const api = useApi();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const categoryParam = params.get("category");
  const categoryId = categoryParam ? Number(categoryParam) : null;
  const addTab = params.get("add") === "memo" ? "memo" : params.get("add") === "paper" ? "paper" : "url";
  const view = categoryId !== null || params.get("view") === "grouped" ? "grouped" : "recent";
  const searchRef = useRef<HTMLInputElement>(null);

  const list = useLoad(
    () => (categoryId !== null ? api.listDocuments({ category_id: categoryId, limit: 50 }) : api.listDocuments({ limit: 10 })),
    [api, categoryId],
  );
  const categories = useLoad(() => api.listCategories(), [api]);

  const items = useMemo(() => {
    const all = list.data?.items ?? [];
    // 처리 중 항목은 맨 위(나머지 순서는 그대로)
    return [...all.filter((d) => isUnfinished(d.status)), ...all.filter((d) => !isUnfinished(d.status))];
  }, [list.data]);
  const unfinished = items.some((d) => isUnfinished(d.status));

  usePolling(() => list.reload(), unfinished);
  // 처리 중이던 것이 모두 끝났을 때만 카테고리를 다시 읽는다(간격마다 읽지 않는다)
  const wasUnfinished = useRef(false);
  useEffect(() => {
    if (wasUnfinished.current && !unfinished) void categories.reload();
    wasUnfinished.current = unfinished;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [unfinished]);

  const refresh = () => {
    void list.reload();
    void categories.reload();
  };

  const setView = (v: string) => {
    const next = new URLSearchParams(params);
    next.delete("category");
    if (v === "grouped") next.set("view", "grouped");
    else next.delete("view");
    setParams(next);
  };
  const pickCategory = (id: number | null) => {
    const next = new URLSearchParams(params);
    if (id === null) next.delete("category");
    else next.set("category", String(id));
    next.set("view", "grouped");
    setParams(next);
  };

  const onSearch = (e: FormEvent) => {
    e.preventDefault();
    const q = searchRef.current?.value.trim();
    if (q) navigate(`/search?q=${encodeURIComponent(q)}`);
  };

  const cats = categories.data?.items ?? [];
  const shown = cats.filter((c) => c.document_count > 0 || c.id === categoryId);
  const selected = cats.find((c) => c.id === categoryId);

  return (
    <div className="mx-auto max-w-[1100px] space-y-6 p-6">
      <h1 className="sr-only">{t("home.title")}</h1>

      <form onSubmit={onSearch} role="search" className="flex gap-2">
        <label htmlFor="home-search" className="sr-only">
          {t("home.searchLabel")}
        </label>
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-t3" aria-hidden />
          <Input
            id="home-search"
            ref={searchRef}
            large
            data-global-search
            placeholder={t("home.searchPlaceholder")}
            className="pl-9"
            onKeyDown={(e) => {
              if (e.key === "Enter" && e.nativeEvent.isComposing) e.preventDefault(); // 한글 조합 중 Enter 는 확정만
            }}
          />
        </div>
        <Button type="submit" variant="primary" size="lg">
          {t("home.searchButton")}
        </Button>
      </form>

      <div className="grid gap-4 md:grid-cols-2">
        <UploadArea onUploaded={refresh} />
        <AddCard initialTab={addTab} onAdded={refresh} />
      </div>

      <section aria-labelledby="recent-title">
        <div className="mb-2 flex items-center justify-between">
          <h2 id="recent-title" className="text-base font-semibold leading-6 text-t1">
            {view === "grouped" ? t("home.grouped.title") : t("home.recent.title")}
          </h2>
          <Tabs value={view} onValueChange={setView}>
            <TabsList aria-label={t("home.recent.viewLabel")} className="h-8 gap-3">
              <TabsTrigger value="recent" className="h-8">
                {t("home.recent.viewRecent")}
              </TabsTrigger>
              <TabsTrigger value="grouped" className="h-8">
                {t("home.recent.viewGrouped")}
              </TabsTrigger>
            </TabsList>
          </Tabs>
        </div>

        {view === "grouped" && (
          <CategoryGrid categories={shown} loading={categories.loading} selectedId={categoryId} onPick={pickCategory} />
        )}

        {view === "grouped" && categoryId !== null && selected && (
          <div className="mb-2 mt-4 flex items-center justify-between">
            <h3 className="text-sm font-medium text-t1">{t("home.grouped.selected", { name: selected.name })}</h3>
            <Button size="sm" variant="ghost" onClick={() => pickCategory(null)}>
              {t("home.grouped.all")}
            </Button>
          </div>
        )}

        {view === "grouped" && categoryId === null ? null : list.loading && !list.data ? (
          <DocRowSkeleton />
        ) : list.error && !list.data ? (
          <p role="alert" className="py-6 text-center text-sm text-danger">
            {t("common.loadFailed")}
          </p>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center gap-1 py-12 text-center">
            <Inbox className="size-8 text-t3" aria-hidden />
            <p className="text-base font-semibold text-t1">{categoryId !== null ? t("home.grouped.empty") : t("home.recent.emptyTitle")}</p>
            {categoryId === null && <p className="text-sm text-t3">{t("home.recent.emptyHelp")}</p>}
          </div>
        ) : (
          <ul aria-label={t("home.recent.title")} className="space-y-0.5">
            {items.map((d) => (
              <DocRow key={d.id} doc={d} />
            ))}
          </ul>
        )}
        {unfinished && <p className="mt-2 text-xs text-t3">{t("home.recent.updating")}</p>}
      </section>
    </div>
  );
}

function CategoryGrid({
  categories,
  loading,
  selectedId,
  onPick,
}: {
  categories: Category[];
  loading: boolean;
  selectedId: number | null;
  onPick: (id: number) => void;
}) {
  const { t } = useTranslation();
  if (loading) return <DocRowSkeleton />;
  if (categories.length === 0) return <p className="py-6 text-center text-sm text-t3">{t("home.grouped.noCategories")}</p>;
  return (
    <ul aria-label={t("home.grouped.categoryLabel")} className="grid grid-cols-3 gap-3">
      {categories.map((c) => (
        <li key={c.id}>
          <button
            type="button"
            onClick={() => onPick(c.id)}
            aria-pressed={c.id === selectedId}
            className={
              "flex w-full items-center gap-2 rounded-[var(--radius-md)] border p-3 text-left hover:bg-bg3 " +
              (c.id === selectedId ? "border-accent bg-accent-soft" : "border-line-subtle bg-bg2 hover:border-line")
            }
          >
            <CategoryMarker colorIndex={c.color_index} className="size-3.5" />
            <span className="min-w-0 flex-1 truncate text-sm font-medium text-t1">{c.name}</span>
            <span className="font-mono text-xs text-t3">{t("home.grouped.count", { count: c.document_count })}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
