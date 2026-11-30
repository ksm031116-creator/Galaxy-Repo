import { useTranslation } from "react-i18next";
import type { LegendEntry } from "../core/labels";
import { CATEGORY_COLORS, CATEGORY_SHAPES, PENDING_COLOR } from "../core/palette";

interface Props {
  entries: LegendEntry[];
  focusKey: string | null;
  hidden: ReadonlySet<string>;
  onFocus: (key: string | null) => void;
  onToggleHidden: (key: string) => void;
}

const TIER_ALPHA = [1, 0.8, 0.6, 0.4];

export function Legend({ entries, focusKey, hidden, onFocus, onToggleHidden }: Props) {
  const { t } = useTranslation();
  return (
    <section className="galaxy-legend" aria-label={t("galaxy.legend.title")}>
      <h2>{t("galaxy.legend.title")}</h2>
      <ul>
        {entries.map((e) => {
          const isHidden = hidden.has(e.key);
          const name = e.key === "other" ? t("galaxy.legend.other") : e.name;
          return (
            <li key={e.key} className={isHidden ? "is-hidden" : undefined}>
              <button
                type="button"
                className="galaxy-legend-row"
                aria-pressed={focusKey === e.key}
                title={t("galaxy.legend.focus", { name })}
                onClick={() => onFocus(focusKey === e.key ? null : e.key)}
              >
                <span className="galaxy-legend-shape" style={{ color: CATEGORY_COLORS[e.colorIndex] }} aria-hidden="true">
                  {CATEGORY_SHAPES[e.colorIndex]}
                </span>
                <span className="galaxy-legend-name">{name}</span>
                <span className="galaxy-legend-count">{e.count}</span>
              </button>
              <button
                type="button"
                className="galaxy-legend-eye"
                aria-pressed={isHidden}
                aria-label={isHidden ? t("galaxy.legend.show", { name }) : t("galaxy.legend.hide", { name })}
                onClick={() => onToggleHidden(e.key)}
              >
                {isHidden ? "◌" : "◉"}
              </button>
            </li>
          );
        })}
      </ul>
      <p className="galaxy-legend-help">{t("galaxy.legend.colorHelp")}</p>
      <p className="galaxy-legend-help">{t("galaxy.legend.brightHelp")}</p>
      <div className="galaxy-legend-tiers" aria-hidden="true">
        {TIER_ALPHA.map((a, i) => (
          <span key={i} className="galaxy-legend-tier">
            <i style={{ opacity: a, width: 12 - i * 2, height: 12 - i * 2 }} />
            {t(`galaxy.legend.tier${i}`)}
          </span>
        ))}
      </div>
      <ul className="galaxy-legend-tier-text">
        {TIER_ALPHA.map((a, i) => (
          <li key={i}>
            {t(`galaxy.legend.tier${i}`)}: {Math.round(a * 100)}%
          </li>
        ))}
      </ul>
      <p className="galaxy-legend-help">
        <span style={{ color: PENDING_COLOR }} aria-hidden="true">
          ◌{" "}
        </span>
        {t("galaxy.legend.pending")}
      </p>
    </section>
  );
}
