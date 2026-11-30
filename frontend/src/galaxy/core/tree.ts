import type { GalaxyCategory } from "./types";

/** 자기 자신과 모든 아래 카테고리의 번호 */
export function descendantIdsOf(categories: GalaxyCategory[], rootId: number): Set<number> {
  const ids = new Set<number>([rootId]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const c of categories) {
      if (c.parent_id !== null && ids.has(c.parent_id) && !ids.has(c.id)) {
        ids.add(c.id);
        grew = true;
      }
    }
  }
  return ids;
}

/** 위로 거슬러 올라간 경로: [최상위, ..., 자기] */
export function pathOf(categories: GalaxyCategory[], id: number): GalaxyCategory[] {
  const byId = new Map(categories.map((c) => [c.id, c]));
  const out: GalaxyCategory[] = [];
  let cur = byId.get(id);
  let guard = 0;
  while (cur && guard++ < 20) {
    out.unshift(cur);
    cur = cur.parent_id === null ? undefined : byId.get(cur.parent_id);
  }
  return out;
}
