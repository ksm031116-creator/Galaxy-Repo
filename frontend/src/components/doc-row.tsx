import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ExternalLink, FileText, GraduationCap, Link2, Pencil, StickyNote, type LucideIcon } from "lucide-react";
import type { DocumentKind, DocumentSummary } from "../shared/api/types";
import { errorKey } from "../shared/api/errors";
import { formatDate } from "../lib/format";
import { CategoryBadge, StatusBadge, categoryPathText } from "./badges";
import { Tip } from "./ui/tooltip";

const KIND_ICON: Record<DocumentKind, LucideIcon> = { file: FileText, url: Link2, memo: StickyNote, paper: GraduationCap };

/** 목록 행: 종류 아이콘, 제목, 카테고리, 상태, 날짜. 호버/포커스 때 동작 아이콘이 나타난다. */
export function DocRow({ doc }: { doc: DocumentSummary }) {
  const { t, i18n } = useTranslation();
  const Icon = KIND_ICON[doc.kind];
  const failed = doc.status === "convert_failed" || doc.status === "ai_failed" || doc.status === "waiting_ai";
  return (
    <li className="group relative flex min-h-[var(--row-h)] items-center gap-3 rounded-[var(--radius-sm)] px-3 py-1.5 hover:bg-bg3 focus-within:bg-bg3">
      <span title={t(`kind.${doc.kind}`)} className="text-t3">
        <Icon className="size-4" aria-hidden />
        <span className="sr-only">{t(`kind.${doc.kind}`)}</span>
      </span>
      <div className="min-w-0 flex-1">
        <Link to={`/documents/${doc.id}`} className="block truncate text-sm font-medium leading-5 text-t1 hover:underline">
          {doc.title}
        </Link>
        {doc.category && doc.category.path.length > 1 && (
          <p className="truncate text-xs leading-4 text-t3" data-testid="category-path">
            {categoryPathText(doc.category)}
          </p>
        )}
        {failed && doc.status_detail && (
          <p className="truncate text-xs leading-4 text-t3">{t("row.failureReason", { reason: t(errorKey(doc.status_detail)) })}</p>
        )}
      </div>
      <span className="hidden items-center gap-1 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 md:flex">
        <Tip label={t("row.open")}>
          <Link to={`/documents/${doc.id}`} aria-label={`${t("row.open")}: ${doc.title}`} className="grid size-7 place-items-center rounded-[var(--radius-sm)] text-t3 hover:bg-bg4 hover:text-t1">
            <ExternalLink className="size-3.5" aria-hidden />
          </Link>
        </Tip>
        <Tip label={t("row.edit")} shortcut="E">
          <Link to={`/documents/${doc.id}/edit`} aria-label={`${t("row.edit")}: ${doc.title}`} className="grid size-7 place-items-center rounded-[var(--radius-sm)] text-t3 hover:bg-bg4 hover:text-t1">
            <Pencil className="size-3.5" aria-hidden />
          </Link>
        </Tip>
      </span>
      <CategoryBadge category={doc.category} />
      <StatusBadge status={doc.status} />
      <time dateTime={doc.created_at} className="w-28 shrink-0 text-right font-mono text-xs text-t3">
        {formatDate(doc.created_at, i18n.language)}
      </time>
    </li>
  );
}

export function DocRowSkeleton() {
  return (
    <ul aria-hidden className="space-y-1">
      {[0, 1, 2, 3].map((i) => (
        <li key={i} className="skeleton h-9 bg-bg3" />
      ))}
    </ul>
  );
}
