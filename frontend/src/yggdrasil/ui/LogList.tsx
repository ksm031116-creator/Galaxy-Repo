import { useRef } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "../../lib/utils";
import { formatDate, formatExact } from "../../lib/format";
import type { ActorKind, Commit } from "../../shared/api/types";
import { actorName, commitSentence, fieldLabel } from "../core/commitText";
import { NodeMark } from "./Legend";

export interface LogFilters {
  documentId: number | null;
  categoryId: number | null;
  actor: ActorKind | null;
}

interface Props {
  items: Commit[];
  selectedId: string | null;
  onSelect: (c: Commit) => void;
  hasMore: boolean;
  loadingMore: boolean;
  onMore: () => void;
  loading: boolean;
  error: string | null;
  filters: LogFilters;
  onFilters: (f: LogFilters) => void;
  documents: { id: number; title: string }[];
  categories: { id: number; name: string }[];
}

/** git log 같은 변경 목록. 위아래 화살표로 오가고 Enter/Space 로 고른다(나무와 같은 선택을 쓴다). */
export function LogList({ items, selectedId, onSelect, hasMore, loadingMore, onMore, loading, error, filters, onFilters, documents, categories }: Props) {
  const { t, i18n } = useTranslation();
  const list = useRef<HTMLUListElement>(null);

  const move = (e: React.KeyboardEvent, i: number) => {
    const rows = list.current?.querySelectorAll<HTMLButtonElement>("button[data-row]");
    if (!rows) return;
    let to = -1;
    if (e.key === "ArrowDown") to = Math.min(rows.length - 1, i + 1);
    else if (e.key === "ArrowUp") to = Math.max(0, i - 1);
    else if (e.key === "Home") to = 0;
    else if (e.key === "End") to = rows.length - 1;
    if (to >= 0) {
      e.preventDefault();
      rows[to].focus();
    }
  };

  return (
    <section aria-label={t("yggdrasil.log.title")} className="ygg-log">
      <h2 className="mb-2 text-sm font-semibold text-t1">{t("yggdrasil.log.title")}</h2>
      <div className="mb-2 flex flex-wrap gap-2 text-xs">
        <label className="flex items-center gap-1 text-t3">
          {t("yggdrasil.log.filterDocument")}
          <select
            className="ygg-select"
            value={filters.documentId ?? ""}
            onChange={(e) => onFilters({ ...filters, documentId: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">{t("yggdrasil.log.all")}</option>
            {documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.title}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1 text-t3">
          {t("yggdrasil.log.filterCategory")}
          <select
            className="ygg-select"
            value={filters.categoryId ?? ""}
            onChange={(e) => onFilters({ ...filters, categoryId: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">{t("yggdrasil.log.all")}</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1 text-t3">
          {t("yggdrasil.log.filterActor")}
          <select className="ygg-select" value={filters.actor ?? ""} onChange={(e) => onFilters({ ...filters, actor: (e.target.value || null) as ActorKind | null })}>
            <option value="">{t("yggdrasil.log.all")}</option>
            <option value="user">{t("yggdrasil.actorKind.user")}</option>
            <option value="ai">{t("yggdrasil.actorKind.ai")}</option>
            <option value="system">{t("yggdrasil.actorKind.system")}</option>
          </select>
        </label>
      </div>

      {error && (
        <p role="alert" className="py-2 text-sm text-danger">
          {error}
        </p>
      )}
      {loading && items.length === 0 && <p className="py-2 text-sm text-t3">{t("common.loading")}</p>}
      {!loading && !error && items.length === 0 && <p className="py-2 text-sm text-t3">{t("yggdrasil.log.empty")}</p>}

      <ul ref={list} className="ygg-loglist" aria-label={t("yggdrasil.log.listLabel")}>
        {items.map((c, i) => (
          <li key={`${c.document_id}-${c.id}`}>
            <button
              type="button"
              data-row
              data-commit={c.id}
              aria-pressed={selectedId === c.id}
              aria-current={selectedId === c.id ? "true" : undefined}
              onClick={() => onSelect(c)}
              onKeyDown={(e) => move(e, i)}
              className={cn("ygg-logrow", selectedId === c.id && "is-selected")}
            >
              <span className="flex items-center gap-2">
                <code className="font-mono text-xs text-accent-text">{c.id}</code>
                {c.is_head && <span className="ygg-head">HEAD</span>}
                <NodeMark commit={c} />
                <span className="min-w-0 flex-1 truncate text-[13px] text-t1">{c.document_title}</span>
                <time dateTime={c.at} title={formatExact(c.at, i18n.language)} className="shrink-0 font-mono text-xs text-t3">
                  {relativeTime(c.at, i18n.language)}
                </time>
              </span>
              <span className="mt-0.5 flex flex-wrap items-center gap-x-3 text-xs text-t3">
                <span>{commitSentence(t, c)}</span>
                {c.fields.length > 0 && <span>{c.fields.map((f) => fieldLabel(t, f)).join(", ")}</span>}
                {(c.added_lines > 0 || c.removed_lines > 0) && (
                  <span className="font-mono">
                    <span className="text-success">+{c.added_lines}</span> <span className="text-danger">{"−"}{c.removed_lines}</span>
                  </span>
                )}
                {c.recorded_at && <span className="rounded-sm border border-line-subtle px-1 text-[11px]">{t("yggdrasil.history.badge")}</span>}
                <span className="sr-only">{actorName(t, c)}</span>
              </span>
              {c.note && (
                <span className="mt-0.5 block truncate font-mono text-xs text-t3" title={c.note} data-testid="ygg-log-note">
                  <span className="sr-only">{t("yggdrasil.history.note")}: </span>
                  {c.note}
                </span>
              )}
            </button>
          </li>
        ))}
      </ul>
      {hasMore && (
        <button type="button" className="ygg-more" disabled={loadingMore} onClick={onMore}>
          {loadingMore ? t("common.loading") : t("yggdrasil.log.more")}
        </button>
      )}
    </section>
  );
}

/** "3분 전" 같은 상대 시간. 한 달이 넘으면 날짜로 보인다. */
export function relativeTime(iso: string, lang: string, now: number = Date.now()): string {
  const d = new Date(iso).getTime();
  if (Number.isNaN(d)) return iso;
  const sec = Math.round((d - now) / 1000);
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  const abs = Math.abs(sec);
  if (abs < 60) return rtf.format(sec, "second");
  if (abs < 3600) return rtf.format(Math.round(sec / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(sec / 3600), "hour");
  if (abs < 86400 * 30) return rtf.format(Math.round(sec / 86400), "day");
  return formatDate(iso, lang);
}
