import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  AlertTriangle,
  Check,
  Circle,
  CircleDashed,
  Clock,
  Diamond,
  Hexagon,
  Loader2,
  Moon,
  Pentagon,
  Plus,
  Square,
  Star,
  Triangle,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { cn } from "../lib/utils";
import { paletteIndex } from "../lib/format";
import type { CategoryPathItem, CategoryRef, DocumentStatus } from "../shared/api/types";

const STATUS_STYLE: Record<DocumentStatus, { icon: LucideIcon; cls: string; spin?: string }> = {
  queued: { icon: Circle, cls: "text-t3 bg-bg3" },
  converting: { icon: Loader2, cls: "text-info bg-info-soft", spin: "animate-spin" },
  indexing: { icon: Loader2, cls: "text-info bg-info-soft", spin: "animate-spin" },
  analyzing: { icon: Loader2, cls: "text-accent-text bg-accent-soft", spin: "animate-[spin_2s_linear_infinite]" },
  waiting_ai: { icon: Clock, cls: "text-warning bg-warning-soft" },
  done: { icon: Check, cls: "text-success bg-success-soft" },
  convert_failed: { icon: XCircle, cls: "text-danger bg-danger-soft" },
  ai_failed: { icon: AlertTriangle, cls: "text-danger bg-danger-soft" },
};

/** `마케팅 > 브랜드` 형태의 경로 글자. 목록, 검색 결과, 자료 보기가 같은 모양을 쓴다. */
export function categoryPathText(category: CategoryRef | null): string {
  if (!category) return "";
  return (category.path.length ? category.path.map((p) => p.name) : [category.name]).join(" > ");
}

/** 처리 상태: 색만이 아니라 모양과 글자로 구분한다. */
export function StatusBadge({ status, className }: { status: DocumentStatus; className?: string }) {
  const { t } = useTranslation();
  const s = STATUS_STYLE[status];
  const Icon = s.icon;
  return (
    <span
      data-status={status}
      className={cn("inline-flex h-5 items-center gap-1 rounded-[var(--radius-xs)] px-1.5 text-[11px] font-medium leading-4", s.cls, className)}
    >
      <Icon className={cn("size-3", s.spin)} aria-hidden />
      {t(`status.${status}`)}
    </span>
  );
}

const SHAPES: LucideIcon[] = [Circle, Square, Triangle, Diamond, Pentagon, Star, Plus, Hexagon, Moon, CircleDashed];

/** 카테고리 표시: 색 + 모양 + 이름. 색은 점에만 쓰고 글자는 본문색이다. */
export function CategoryMarker({ colorIndex, className }: { colorIndex: number; className?: string }) {
  const i = paletteIndex(colorIndex);
  const Shape = SHAPES[i];
  return <Shape aria-hidden className={cn("size-3 shrink-0", className)} style={{ color: `var(--cat-${i + 1})` }} fill="currentColor" />;
}

export function CategoryBadge({ category, className }: { category: CategoryRef | null; className?: string }) {
  const { t } = useTranslation();
  const name = category?.name ?? t("common.uncategorized");
  return (
    <span title={categoryPathText(category) || undefined} className={cn("inline-flex h-5 max-w-[180px] items-center gap-1 rounded-[var(--radius-xs)] bg-bg3 px-1.5 text-[11px] font-medium text-t2", className)}>
      {category && <CategoryMarker colorIndex={category.color_index} />}
      <span className="truncate">{name}</span>
    </span>
  );
}

/** `자연과학 > 천문학 > 은하` 형태. 조각마다 홈의 카테고리별 보기로 이어진다. */
export function CategoryPath({ category }: { category: CategoryRef | null }) {
  const { t } = useTranslation();
  if (!category) return <span className="text-t3">{t("common.uncategorized")}</span>;
  const path: CategoryPathItem[] = category.path.length ? category.path : [{ id: category.id, name: category.name }];
  return (
    <nav aria-label={t("doc.category")} className="flex flex-wrap items-center gap-1 text-[13px]">
      <CategoryMarker colorIndex={category.color_index} />
      {path.map((p, i) => (
        <span key={p.id} className="inline-flex items-center gap-1">
          {i > 0 && <span className="text-t3" aria-hidden>{">"}</span>}
          <Link to={`/categories?selected=${p.id}`} className="rounded-[var(--radius-xs)] text-t2 hover:text-t1 hover:underline">
            {p.name}
          </Link>
        </span>
      ))}
    </nav>
  );
}
