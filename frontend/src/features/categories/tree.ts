import type { Category } from "../../shared/api/types";

export interface TreeNode {
  category: Category;
  children: TreeNode[];
  /** 1부터 시작하는 단계(맨 위 = 1) */
  level: number;
  /** 바로 들어 있는 자료 수 + 모든 하위 카테고리의 자료 수 */
  total: number;
}

/** 납작한 목록을 parent_id 로 나무로 만든다. 서버 순서를 지키고 "미분류"는 맨 뒤에 둔다. */
export function buildTree(items: Category[]): TreeNode[] {
  const ids = new Set(items.map((c) => c.id));
  const byParent = new Map<number | null, Category[]>();
  for (const c of items) {
    // 부모가 목록에 없으면 맨 위로 올린다
    const key = c.parent_id !== null && ids.has(c.parent_id) ? c.parent_id : null;
    byParent.set(key, [...(byParent.get(key) ?? []), c]);
  }
  const seen = new Set<number>();
  const make = (c: Category, level: number): TreeNode => {
    seen.add(c.id);
    const children = (byParent.get(c.id) ?? []).filter((x) => !seen.has(x.id)).map((x) => make(x, level + 1));
    return { category: c, children, level, total: c.document_count + children.reduce((s, n) => s + n.total, 0) };
  };
  const roots = (byParent.get(null) ?? []).map((c) => make(c, 1));
  // 순환 때문에 어디에도 닿지 못한 것은 맨 위로 올려 사라지지 않게 한다
  for (const c of items) if (!seen.has(c.id)) roots.push(make(c, 1));
  return [...roots.filter((n) => !n.category.is_uncategorized), ...roots.filter((n) => n.category.is_uncategorized)];
}

/** 맨 위 카테고리부터 해당 카테고리까지의 이름. 모르는 번호면 빈 목록. */
export function breadcrumb(items: Category[], id: number): string[] {
  const byId = new Map(items.map((c) => [c.id, c]));
  const names: string[] = [];
  const seen = new Set<number>();
  for (let c = byId.get(id); c && !seen.has(c.id); c = c.parent_id !== null ? byId.get(c.parent_id) : undefined) {
    seen.add(c.id);
    names.unshift(c.name);
  }
  return names;
}

/** 펼친 노드의 자식까지만 화면에 보이는 순서로 펼친 목록 */
export function visibleNodes(roots: TreeNode[], expanded: Set<number>): TreeNode[] {
  const out: TreeNode[] = [];
  const walk = (nodes: TreeNode[]) => {
    for (const n of nodes) {
      out.push(n);
      if (expanded.has(n.category.id)) walk(n.children);
    }
  };
  walk(roots);
  return out;
}
