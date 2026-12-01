import { useId } from "react";
import { useTranslation } from "react-i18next";
import { CollapseToggle } from "../../components/ui/collapse-toggle";
import { useCollapsed } from "../../shared/collapsePref";
import type { LegendEntry } from "../core/labels";
import { DIRECT_COLOR, DIRECT_SHAPE } from "../core/drill";
import { CATEGORY_COLORS, CATEGORY_SHAPES, PENDING_COLOR } from "../core/palette";

interface Props {
  /** 전체면 맨 위 카테고리, 초점이 있으면 그 바로 아래 카테고리(FR118) */
  entries: LegendEntry[];
  hidden: ReadonlySet<string>;
  /** 줄을 누르면 그 카테고리 안으로 들어간다 */
  onEnter: (categoryId: number) => void;
  onToggleHidden: (key: string) => void;
  /** 초점 카테고리에 바로 든 자료 수(전체 보기면 null) */
  direct: number | null;
}

const TIER_ALPHA = [1, 0.8, 0.6, 0.4];
/** 범례를 접었는지 기억하는 저장소 이름(Yggdrasil Diff 범례와 따로) */
export const LEGEND_COLLAPSED_KEY = "galaxy-legend-collapsed";

export function Legend({ entries, hidden, onEnter, onToggleHidden, direct }: Props) {
  const { t } = useTranslation();
  const [collapsed, toggle] = useCollapsed(LEGEND_COLLAPSED_KEY);
  const bodyId = useId();
  return (
    <section className={collapsed ? "galaxy-legend is-collapsed" : "galaxy-legend"} aria-label={t("galaxy.legend.title")}>
      <h2>
        <CollapseToggle title={t("galaxy.legend.title")} collapsed={collapsed} onToggle={toggle} controls={bodyId} />
      </h2>
      <div id={bodyId} hidden={collapsed}>
        <ul>
          {entries.map((e) => {
            const isHidden = hidden.has(e.key);
            const name = e.key === "other" ? t("galaxy.legend.other") : e.name;
            return (
              <li key={e.key} className={isHidden ? "is-hidden" : undefined}>
                {e.categoryId !== null ? (
                  <button
                    type="button"
                    className="galaxy-legend-row"
                    aria-label={t("galaxy.drill.enter", { name })}
                    title={t("galaxy.drill.enter", { name })}
                    onClick={() => onEnter(e.categoryId as number)}
                  >
                    <LegendRowBody colorIndex={e.colorIndex} name={name} count={e.count} />
                  </button>
                ) : (
                  <span className="galaxy-legend-row">
                    <LegendRowBody colorIndex={e.colorIndex} name={name} count={e.count} />
                  </span>
                )}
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
          {direct !== null && direct > 0 && (
            <li>
              <span className="galaxy-legend-row">
                <span className="galaxy-legend-shape" style={{ color: DIRECT_COLOR }} aria-hidden="true">
                  {DIRECT_SHAPE}
                </span>
                <span className="galaxy-legend-name">{t("galaxy.drill.direct")}</span>
                <span className="galaxy-legend-count">{direct}</span>
              </span>
            </li>
          )}
        </ul>
        <p className="galaxy-legend-help">{t("galaxy.drill.help")}</p>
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
      </div>
    </section>
  );
}

function LegendRowBody({ colorIndex, name, count }: { colorIndex: number; name: string; count: number }) {
  return (
    <>
      <span className="galaxy-legend-shape" style={{ color: CATEGORY_COLORS[colorIndex] }} aria-hidden="true">
        {CATEGORY_SHAPES[colorIndex]}
      </span>
      <span className="galaxy-legend-name">{name}</span>
      <span className="galaxy-legend-count">{count}</span>
    </>
  );
}
