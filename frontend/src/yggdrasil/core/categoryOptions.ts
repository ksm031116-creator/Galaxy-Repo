// 변경 목록·나무의 "카테고리" 고르기 항목: 아래 카테고리까지, 맨 위부터의 경로로(예: 학습 › 생성형 AI와 서비스개발 › 기말 과제).
import type { Category } from "../../shared/api/types";

export const PATH_SEPARATOR = " › ";

export interface CategoryOption {
  id: number;
  name: string;
}

/** 나무 순서(부모 다음에 자식, 같은 단계는 받은 순서)로, 자기와 아래에 자료가 하나도 없는 카테고리는 뺀다. */
export function categoryOptions(items: Category[]): CategoryOption[] {
  const children = new Map<number | null, Category[]>();
  const ids = new Set(items.map((c) => c.id));
  for (const c of items) {
    const parent = c.parent_id !== null && ids.has(c.parent_id) ? c.parent_id : null;
    children.set(parent, [...(children.get(parent) ?? []), c]);
  }
  const total = new Map<number, number>();
  const count = (c: Category, seen: Set<number>): number => {
    if (seen.has(c.id)) return 0;
    seen.add(c.id);
    const n = c.document_count + (children.get(c.id) ?? []).reduce((s, k) => s + count(k, seen), 0);
    total.set(c.id, n);
    return n;
  };
  for (const root of children.get(null) ?? []) count(root, new Set());
  const out: CategoryOption[] = [];
  const walk = (parent: number | null, prefix: string[], seen: Set<number>) => {
    for (const c of children.get(parent) ?? []) {
      if (seen.has(c.id) || !total.get(c.id)) continue;
      seen.add(c.id);
      const path = [...prefix, c.name];
      out.push({ id: c.id, name: path.join(PATH_SEPARATOR) });
      walk(c.id, path, seen);
    }
  };
  walk(null, [], new Set());
  return out;
}

/** 고른 카테고리의 맨 위 조상의 color_index(첫 화면에서 그 가지가 받은 색). 모르는 카테고리이거나 고르지 않았으면 null */
export function topColorIndex(items: Category[], categoryId: number | null): number | null {
  const byId = new Map(items.map((c) => [c.id, c]));
  let c = categoryId === null ? undefined : byId.get(categoryId);
  if (!c) return null;
  const seen = new Set<number>();
  while (c.parent_id !== null && byId.has(c.parent_id) && !seen.has(c.id)) {
    seen.add(c.id);
    c = byId.get(c.parent_id)!;
  }
  return c.color_index;
}
