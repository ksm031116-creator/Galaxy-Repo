import { ChevronDown } from "lucide-react";
import { useTranslation } from "react-i18next";
import { cn } from "../../lib/utils";

interface Props {
  /** 보이는 제목(접혀도 이 한 줄은 남는다) */
  title: string;
  collapsed: boolean;
  onToggle: () => void;
  /** 접히는 내용의 id */
  controls: string;
  className?: string;
}

/** 범례 같은 상자의 머리: 제목과 접기/펼치기 화살표를 한 버튼으로. 이름은 "범례 접기 / 범례 펼치기"로 읽힌다. */
export function CollapseToggle({ title, collapsed, onToggle, controls, className }: Props) {
  const { t } = useTranslation();
  const label = collapsed ? t("legendToggle.expand") : t("legendToggle.collapse");
  return (
    <button
      type="button"
      className={cn("collapse-toggle", className)}
      aria-expanded={!collapsed}
      aria-controls={controls}
      aria-label={label}
      title={label}
      onClick={onToggle}
    >
      <span className="collapse-toggle-title">{title}</span>
      <ChevronDown aria-hidden className={cn("size-3.5 shrink-0 transition-transform duration-[var(--dur-fast)]", collapsed && "-rotate-90")} />
    </button>
  );
}
