import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Link2 } from "lucide-react";
import { CategoryBadge } from "../../components/badges";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import { useLoad } from "../../shared/hooks";

/** 자료 보기의 "관련 자료"(FR33): 내용이 비슷한 자료를 비슷한 정도와 함께 보여 준다 */
export function RelatedBlock({ id }: { id: number }) {
  const { t } = useTranslation();
  const api = useApi();
  const related = useLoad(() => api.listRelated(id), [api, id]);
  const items = related.data?.items ?? [];
  return (
    <section aria-labelledby="related-title" data-testid="related" className="rounded-[var(--radius-md)] border border-line-subtle bg-bg2 p-4">
      <h2 id="related-title" className="mb-2 flex items-center gap-2 text-base font-semibold leading-6 text-t1">
        <Link2 className="size-4 text-accent-text" aria-hidden />
        {t("related.title")}
      </h2>
      {related.loading && !related.data ? (
        <p className="text-sm text-t3">{t("common.loading")}</p>
      ) : related.error && !related.data ? (
        <p role="alert" className="text-sm text-danger">
          {t(errorKey(codeOf(related.error)))}
        </p>
      ) : items.length === 0 ? (
        <p className="text-sm text-t3">{t("related.empty")}</p>
      ) : (
        <ul className="divide-y divide-line-subtle">
          {items.map((r) => {
            const pct = Math.round(Math.max(0, Math.min(1, r.score)) * 100);
            return (
              <li key={r.document.id} className="flex items-center gap-3 py-2 text-[13px]">
                <Link to={`/documents/${r.document.id}`} className="min-w-0 flex-1 truncate font-medium text-t1 hover:underline">
                  {r.document.title}
                </Link>
                <CategoryBadge category={r.document.category} />
                <span className="flex w-32 shrink-0 items-center gap-2" title={t("related.similarityHelp")}>
                  <span role="progressbar" aria-label={t("related.similarity")} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} className="h-1.5 flex-1 overflow-hidden rounded-full bg-bg4">
                    <span className="block h-full bg-accent" style={{ width: `${pct}%` }} />
                  </span>
                  <span className="w-16 text-right font-mono text-xs text-t2">{t("related.percent", { value: pct })}</span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
