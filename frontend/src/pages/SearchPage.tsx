import { useRef, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Info, Search, SearchX } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input, Label, Select } from "../components/ui/input";
import { CategoryBadge, StatusBadge, categoryPathText } from "../components/badges";
import { DocRowSkeleton } from "../components/doc-row";
import { AnswerPanel } from "../features/search/AnswerPanel";
import { highlight } from "../features/search/highlight";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { useLoad } from "../shared/hooks";
import type { DocumentKind, SearchResult } from "../shared/api/types";

/** 검색 결과(SC04): 일반 결과, 뜻 검색 불가 안내, AI 답변 카드, 거르기 */
export function SearchPage() {
  const { t } = useTranslation();
  const api = useApi();
  const [params, setParams] = useSearchParams();
  const q = params.get("q")?.trim() ?? "";
  const ask = params.get("ask") === "1";
  const categoryId = params.get("category") ? Number(params.get("category")) : undefined;
  const kind = (params.get("kind") as DocumentKind | null) ?? undefined;
  const inputRef = useRef<HTMLInputElement>(null);

  const categories = useLoad(() => api.listCategories(), [api]);
  const result = useLoad(
    () => (q ? api.search(q, { category_id: categoryId, kind }) : Promise.resolve(null)),
    [api, q, categoryId, kind],
  );

  const update = (change: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(change)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    setParams(next);
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    update({ q: inputRef.current?.value.trim() || null, ask: null });
  };

  const data = result.data;
  return (
    <div className="mx-auto max-w-[1100px] p-6">
      <h1 className="sr-only">{t("search.title")}</h1>
      <form onSubmit={onSubmit} role="search" className="mb-6 flex gap-2">
        <label htmlFor="search-input" className="sr-only">
          {t("search.searchLabel")}
        </label>
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-t3" aria-hidden />
          <Input
            id="search-input"
            key={q}
            ref={inputRef}
            large
            data-global-search
            defaultValue={q}
            placeholder={t("home.searchPlaceholder")}
            className="pl-9"
            onKeyDown={(e) => {
              if (e.key === "Enter" && e.nativeEvent.isComposing) e.preventDefault();
            }}
          />
        </div>
        <Button type="submit" variant="primary" size="lg">
          {t("home.searchButton")}
        </Button>
      </form>

      {!q ? (
        <div className="flex flex-col items-center gap-1 py-16 text-center">
          <Search className="size-8 text-t3" aria-hidden />
          <p className="text-base font-semibold text-t1">{t("search.emptyQuery")}</p>
          <p className="text-sm text-t3">{t("search.emptyQueryHelp")}</p>
        </div>
      ) : (
        <div className="grid grid-cols-[minmax(0,7fr)_minmax(0,3fr)] gap-6">
          <div className="space-y-4">
            <AnswerPanel key={q} question={q} autoStart={ask} />

            {data && !data.semantic_available && (
              <p role="status" data-testid="keyword-only" className="flex items-center gap-2 rounded-[var(--radius-sm)] bg-info-soft px-3 py-2 text-[13px] text-info">
                <Info className="size-4 shrink-0" aria-hidden />
                {t("search.keywordOnly")}
              </p>
            )}

            <h2 className="text-base font-semibold leading-6 text-t1">
              {t("search.resultsFor", { query: q })}
              {data && <span className="ml-2 font-mono text-xs font-normal text-t3">{t("search.count", { count: data.results.length })}</span>}
            </h2>

            {result.loading && !data ? (
              <DocRowSkeleton />
            ) : result.error ? (
              <p role="alert" className="text-sm text-danger">
                {t("search.failed")}: {t(errorKey(codeOf(result.error)))}
              </p>
            ) : data && data.results.length === 0 ? (
              <div className="flex flex-col items-center gap-1 py-10 text-center">
                <SearchX className="size-8 text-t3" aria-hidden />
                <p className="text-base font-semibold text-t1">{t("search.noResults", { query: q })}</p>
                <p className="text-sm text-t3">{t("search.noResultsHelp")}</p>
              </div>
            ) : (
              <ul className="space-y-2">
                {data?.results.map((r) => <ResultCard key={r.document.id} result={r} query={q} />)}
              </ul>
            )}
          </div>

          <aside aria-label={t("search.filters")} className="space-y-4">
            <div>
              <Label htmlFor="filter-category">{t("doc.category")}</Label>
              <Select id="filter-category" value={categoryId ?? ""} onChange={(e) => update({ category: e.target.value || null })}>
                <option value="">{t("search.filterAll")}</option>
                {categories.data?.items.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="filter-kind">{t("doc.kind")}</Label>
              <Select id="filter-kind" value={kind ?? ""} onChange={(e) => update({ kind: e.target.value || null })}>
                <option value="">{t("search.filterAll")}</option>
                {(["file", "url", "memo", "paper"] as const).map((k) => (
                  <option key={k} value={k}>
                    {t(`kind.${k}`)}
                  </option>
                ))}
              </Select>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}

function ResultCard({ result, query }: { result: SearchResult; query: string }) {
  const { t } = useTranslation();
  const d = result.document;
  const high = result.score >= 0.7;
  return (
    <li className="rounded-[var(--radius-md)] border border-line-subtle bg-bg2 p-4 hover:border-line">
      <div className="flex items-start gap-2">
        <h3 className="min-w-0 flex-1 text-sm font-medium leading-5 text-t1">
          <Link to={`/documents/${d.id}`} className="hover:underline">
            {d.title}
          </Link>
        </h3>
        <StatusBadge status={d.status} />
        <CategoryBadge category={d.category} />
      </div>
      {d.category && d.category.path.length > 1 && (
        <p className="mt-0.5 text-xs text-t3" data-testid="category-path">
          {categoryPathText(d.category)}
        </p>
      )}
      {d.summary && <p className="mt-1 text-[13px] text-t2">{d.summary}</p>}
      <p className="mt-2 line-clamp-2 border-l-2 border-line-strong pl-2 text-[13px] text-t2" data-testid="excerpt">
        {highlight(result.excerpt, query)}
      </p>
      <div className="mt-2 flex items-center gap-3 text-xs text-t3">
        <span>{result.excerpt_from === "meta" ? t("search.fromMeta") : t("search.fromBody")}</span>
        {result.heading_path && <span className="truncate">{t("search.headingPath", { path: result.heading_path })}</span>}
        <span className="ml-auto flex items-center gap-1.5">
          <span className="h-1 w-12 overflow-hidden rounded bg-bg4" aria-hidden>
            <span className="block h-full bg-accent" style={{ width: `${Math.round(result.score * 100)}%` }} />
          </span>
          {high ? t("search.matchHigh") : t("search.matchMid")}
        </span>
        <Button asChild size="sm" variant="secondary">
          <Link to={`/documents/${d.id}`} aria-label={`${t("search.openOriginal")}: ${d.title}`}>
            {t("search.openOriginal")}
          </Link>
        </Button>
      </div>
    </li>
  );
}
