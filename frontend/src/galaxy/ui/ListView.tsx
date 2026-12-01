// WebGL 이 없을 때, 그리고 키보드·스크린 리더용 대체 보기. 은하와 같은 자료를 카테고리별로 보여 준다.
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { CATEGORY_COLORS, CATEGORY_SHAPES } from "../core/palette";
import { pathOf } from "../core/tree";
import type { Galaxy } from "../core/types";

interface Props {
  galaxy: Galaxy;
  /** 검색 결과(없으면 전부) */
  matchIds: ReadonlySet<number> | null;
  selectedId: number | null;
  onSelect: (documentId: number) => void;
  /** 초점 카테고리(FR118). 있으면 그 안의 자료만, 바로 아래 카테고리별로 묶는다. */
  focusId?: number | null;
}

export function ListView({ galaxy, matchIds, selectedId, onSelect, focusId = null }: Props) {
  const { t } = useTranslation();
  const groups = useMemo(() => {
    const map = new Map<number | "pending", { name: string; colorIndex: number; stars: Galaxy["stars"] }>();
    const catById = new Map(galaxy.categories.map((c) => [c.id, c]));
    for (const s of galaxy.stars) {
      if (matchIds && !matchIds.has(s.document_id)) continue;
      const path = s.pending ? [] : pathOf(galaxy.categories, s.category_id);
      let top = path[0];
      if (focusId !== null) {
        const at = path.findIndex((c) => c.id === focusId);
        if (at < 0) continue; // 초점 밖(처리 중 포함)은 보이지 않는다
        top = path[at + 1] ?? path[at]; // 바로 아래 카테고리, 초점에 바로 든 자료는 초점 자신
      }
      const key: number | "pending" = top ? top.id : "pending";
      if (!map.has(key)) {
        const cat = top ?? catById.get(s.category_id);
        map.set(key, { name: top ? top.name : "", colorIndex: ((cat?.color_index ?? 8) as number) % 10, stars: [] });
      }
      map.get(key)!.stars.push(s);
    }
    return [...map.entries()];
  }, [galaxy, matchIds, focusId]);

  return (
    <div className="galaxy-list">
      <h2>{t("galaxy.list.title")}</h2>
      <p className="galaxy-list-caption">{t("galaxy.list.caption")}</p>
      {groups.map(([key, g]) => (
        <section key={String(key)} aria-labelledby={`galaxy-list-${key}`}>
          <h3 id={`galaxy-list-${key}`}>
            <span style={{ color: CATEGORY_COLORS[g.colorIndex] }} aria-hidden="true">
              {CATEGORY_SHAPES[g.colorIndex]}{" "}
            </span>
            {key === "pending" ? t("galaxy.panel.pending") : g.name}
            <span className="galaxy-list-count">{t("galaxy.list.count", { count: g.stars.length })}</span>
          </h3>
          <ul>
            {g.stars.map((s) => (
              <li key={s.document_id}>
                <button type="button" aria-pressed={selectedId === s.document_id} onClick={() => onSelect(s.document_id)}>
                  <span className="galaxy-list-title">{s.title}</span>
                  <span className="galaxy-list-status">{t(`galaxy.status.${s.status}`, { defaultValue: s.status })}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
