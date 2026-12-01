// 카테고리 길 표시(breadcrumb, FR118): 전체 › 연구 › 자율 지게차. 전체 구조(은하)와 Yggdrasil Diff 가 함께 쓴다.
// shadcn/ui Breadcrumb 구성: nav(aria-label) + 순서 목록, 마지막 단계는 aria-current="page", 구분자 ›.
// 색은 둘러싼 칸에서 물려받는다(은하는 늘 검은 바탕, Yggdrasil 은 앱 테마).
import { ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { cn } from "../lib/utils";

export interface TrailItem {
  /** null = 전체 */
  id: number | null;
  name: string;
}

interface Props {
  /** 맨 앞(전체)부터 지금 단계까지 */
  items: readonly TrailItem[];
  onSelect: (id: number | null) => void;
  className?: string;
}

export function CategoryTrail({ items, onSelect, className }: Props) {
  const { t } = useTranslation();
  return (
    <nav aria-label={t("categoryTrail.label")} className={cn("category-trail min-w-0", className)}>
      <ol className="flex min-w-0 flex-wrap items-center gap-0.5 text-[13px]">
        {items.map((item, i) => {
          const last = i === items.length - 1;
          return (
            <li key={item.id ?? "all"} className="flex min-w-0 items-center gap-0.5">
              {i > 0 && <ChevronRight className="size-3.5 shrink-0 opacity-60" aria-hidden />}
              {last ? (
                <span aria-current="page" tabIndex={-1} className="truncate px-1.5 py-0.5 font-[600]">
                  {item.name}
                </span>
              ) : (
                <button
                  type="button"
                  className="truncate rounded-[var(--radius-xs,4px)] px-1.5 py-0.5 opacity-80 hover:underline hover:opacity-100 focus-visible:outline-2 focus-visible:outline-offset-1"
                  onClick={() => onSelect(item.id)}
                >
                  {item.name}
                </button>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** 맨 위부터 그 카테고리까지의 길. parent_id 를 따라 올라간다(순환이 있어도 멈춘다). */
export function trailOf<C extends { id: number; parent_id: number | null; name: string }>(
  categories: readonly C[],
  id: number | null,
  allName: string,
): TrailItem[] {
  const byId = new Map(categories.map((c) => [c.id, c]));
  const out: TrailItem[] = [];
  const seen = new Set<number>();
  for (let c = id === null ? undefined : byId.get(id); c && !seen.has(c.id); c = c.parent_id === null ? undefined : byId.get(c.parent_id)) {
    seen.add(c.id);
    out.unshift({ id: c.id, name: c.name });
  }
  return [{ id: null, name: allName }, ...out];
}
