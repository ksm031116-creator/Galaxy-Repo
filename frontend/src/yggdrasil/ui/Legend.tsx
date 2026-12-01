import { useTranslation } from "react-i18next";
import type { Commit } from "../../shared/api/types";
import { NODE_COLORS, nodeKind, type NodeKind } from "../core/nodeStyle";

/** 마디 모양 하나(작은 SVG). 색만으로 구분하지 않도록 모양도 다르다. */
export function Mark({ kind, size = 14 }: { kind: NodeKind; size?: number }) {
  const c = NODE_COLORS[kind];
  return (
    <svg width={size} height={size} viewBox="0 0 14 14" aria-hidden data-kind={kind} className="shrink-0">
      {kind === "person" && <circle cx="7" cy="7" r="4" fill={c} />}
      {kind === "ai" && <path d="M7 2 L12 7 L7 12 L2 7 Z" fill={c} />}
      {kind === "restore" && <circle cx="7" cy="7" r="4" fill="none" stroke={c} strokeWidth="2" />}
    </svg>
  );
}

export function NodeMark({ commit }: { commit: Pick<Commit, "actor" | "action"> }) {
  return <Mark kind={nodeKind(commit)} />;
}

export function Legend() {
  const { t } = useTranslation();
  return (
    <ul className="ygg-legend" aria-label={t("yggdrasil.legend.title")}>
      {(["person", "ai", "restore"] as const).map((k) => (
        <li key={k} data-legend={k} className="flex items-center gap-1.5">
          <Mark kind={k} />
          {t(`yggdrasil.legend.${k}`)}
        </li>
      ))}
      <li className="text-t3">{t("yggdrasil.legend.order")}</li>
    </ul>
  );
}
