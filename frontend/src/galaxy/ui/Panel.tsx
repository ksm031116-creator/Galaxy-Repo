import { useTranslation } from "react-i18next";
import type { DocumentInfo } from "../api";
import type { GalaxyCategory, GalaxyStar } from "../core/types";

export interface PanelStats {
  total: number;
  recent: number;
  pending: number;
  byCategory: Array<{ id: string; name: string; count: number }>;
}

interface Props {
  query: string;
  onQuery: (q: string) => void;
  onSubmitQuery: () => void;
  matchCount: number | null;
  searchFailed: boolean;
  stats: PanelStats;
  star: GalaxyStar | null;
  path: GalaxyCategory[];
  detail: DocumentInfo | null;
  detailState: "idle" | "loading" | "error";
  onClose: () => void;
  openHref: (id: number) => string;
  onOpen: (id: number) => void;
}

export function Panel(p: Props) {
  const { t } = useTranslation();
  const { star } = p;
  return (
    <aside className="galaxy-panel" aria-label={t("galaxy.title")}>
      <form
        className="galaxy-search"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          p.onSubmitQuery();
        }}
      >
        <input
          type="search"
          value={p.query}
          placeholder={t("galaxy.search.placeholder")}
          aria-label={t("galaxy.search.label")}
          onChange={(e) => p.onQuery(e.target.value)}
        />
        {p.query && (
          <button type="button" className="galaxy-icon-btn" aria-label={t("galaxy.search.clear")} onClick={() => p.onQuery("")}>
            ×
          </button>
        )}
      </form>
      <p className="galaxy-search-status" role="status">
        {p.searchFailed
          ? t("galaxy.search.error")
          : p.matchCount === null
            ? ""
            : p.matchCount === 0
              ? t("galaxy.search.none")
              : t("galaxy.search.matches", { count: p.matchCount })}
      </p>

      {star ? (
        <div className="galaxy-selection">
          <div className="galaxy-selection-head">
            <h2>{star.title}</h2>
            <button type="button" className="galaxy-icon-btn" aria-label={t("galaxy.panel.close")} onClick={p.onClose}>
              ×
            </button>
          </div>
          <dl>
            <dt>{t("galaxy.panel.category")}</dt>
            <dd>{star.pending || p.path.length === 0 ? t("galaxy.panel.pending") : p.path.map((c) => c.name).join(" › ")}</dd>
            <dt>{t("galaxy.panel.status")}</dt>
            <dd>
              <span className="galaxy-badge">{t(`galaxy.status.${star.status}`, { defaultValue: star.status })}</span>
            </dd>
            <dt>{t("galaxy.panel.summary")}</dt>
            <dd>
              {p.detailState === "loading" && t("galaxy.panel.loadingDoc")}
              {p.detailState === "error" && t("galaxy.panel.docError")}
              {p.detailState === "idle" && (p.detail?.summary ? p.detail.summary : t("galaxy.panel.noSummary"))}
            </dd>
          </dl>
          <a
            className="galaxy-primary"
            href={p.openHref(star.document_id)}
            onClick={(e) => {
              e.preventDefault();
              p.onOpen(star.document_id);
            }}
          >
            {t("galaxy.panel.openDocument")}
          </a>
        </div>
      ) : (
        <div className="galaxy-summary">
          <h2>{t("galaxy.panel.summaryTitle")}</h2>
          <dl>
            <dt>{t("galaxy.panel.total")}</dt>
            <dd>{p.stats.total}</dd>
            <dt>{t("galaxy.panel.recent")}</dt>
            <dd>{p.stats.recent}</dd>
            <dt>{t("galaxy.panel.pending")}</dt>
            <dd>{p.stats.pending}</dd>
          </dl>
          <h3>{t("galaxy.panel.categories")}</h3>
          <ul>
            {p.stats.byCategory.map((c) => (
              <li key={c.id}>
                <span>{c.name}</span>
                <span>{c.count}</span>
              </li>
            ))}
          </ul>
          <p className="galaxy-hint">{t("galaxy.panel.hint")}</p>
        </div>
      )}
    </aside>
  );
}
