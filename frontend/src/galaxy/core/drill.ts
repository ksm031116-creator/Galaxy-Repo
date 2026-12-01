// 카테고리로 확대해 들어가기(FR118)의 순수 계산. three.js 도 DOM 도 쓰지 않는다.
//  - 초점 카테고리(focus) 하나를 3D·2D·목록 보기가 함께 쓰고, 주소 ?category= 에 남긴다. null = 전체.
//  - 범례는 초점의 바로 아래 카테고리들이고, 색은 단계마다 팔레트 10색을 다시 나눠 준다(바로 든 자료는 흰색).
import { buildLegend, type LegendEntry } from "./labels";
import type { StarModel } from "./model";
import { CATEGORY_COLORS, hexToRgb } from "./palette";
import { descendantIdsOf } from "./tree";
import type { Galaxy, GalaxyCategory, Vec3 } from "./types";

/** 초점 카테고리에 바로 든 자료의 색과 모양 기호 */
export const DIRECT_COLOR = "#e6e8f0";
export const DIRECT_SHAPE = "◇";
/** 이 수 이하의 별이 초점 안에 있으면 제목을 모두 이름표 후보로 넘긴다 */
export const STAR_TITLE_LIMIT = 40;

function finite(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

/**
 * 서버가 radius·total_document_count 를 주지 않았으면(이 칸이 생기기 전의 기록) 화면에서 계산해 채운다.
 * 서버와 같은 규칙: 묶음 반지름 = max(자기 별까지의 거리, 아래 중심까지의 거리 + 그 반지름, 1). 처리 중 별은 넣지 않는다.
 */
export function normalizeGalaxy(raw: Galaxy): Galaxy {
  const cats = raw.categories as Array<Omit<GalaxyCategory, "radius" | "total_document_count"> & Partial<GalaxyCategory>>;
  if (cats.every((c) => finite(c.radius) && finite(c.total_document_count))) return raw;
  const byId = new Map(cats.map((c) => [c.id, c]));
  const own = new Map<number, number>(cats.map((c) => [c.id, 1]));
  for (const s of raw.stars) {
    const c = s.pending ? undefined : byId.get(s.category_id);
    if (!c) continue;
    const d = Math.hypot(s.position[0] - c.center[0], s.position[1] - c.center[1], s.position[2] - c.center[2]);
    if (d > own.get(c.id)!) own.set(c.id, d);
  }
  const depthOf = (id: number): number => {
    let d = 0;
    const seen = new Set<number>();
    for (let c = byId.get(id); c && c.parent_id !== null && !seen.has(c.id); c = byId.get(c.parent_id)) {
      seen.add(c.id);
      d++;
    }
    return d;
  };
  const radius = new Map(own);
  const total = new Map(cats.map((c) => [c.id, Math.max(0, c.document_count)]));
  const done = new Set<number>();
  // 깊은 것부터 부모로 올린다(순환이 있어도 한 번씩만)
  for (const c of [...cats].sort((a, b) => depthOf(b.id) - depthOf(a.id) || a.id - b.id)) {
    done.add(c.id);
    const p = c.parent_id === null ? undefined : byId.get(c.parent_id);
    if (!p || done.has(p.id)) continue;
    const d = Math.hypot(c.center[0] - p.center[0], c.center[1] - p.center[1], c.center[2] - p.center[2]);
    radius.set(p.id, Math.max(radius.get(p.id)!, d + radius.get(c.id)!));
    total.set(p.id, total.get(p.id)! + total.get(c.id)!);
  }
  return {
    ...raw,
    categories: cats.map((c) => ({
      ...c,
      radius: finite(c.radius) ? c.radius : radius.get(c.id)!,
      total_document_count: finite(c.total_document_count) ? c.total_document_count : total.get(c.id)!,
    })),
  };
}

/** 초점의 바로 아래 카테고리들(번호 순). null 이면 맨 위 카테고리들. */
export function childCategories(categories: readonly GalaxyCategory[], focusId: number | null): GalaxyCategory[] {
  const ids = new Set(categories.map((c) => c.id));
  return categories
    .filter((c) => (focusId === null ? c.parent_id === null || !ids.has(c.parent_id) : c.parent_id === focusId && c.id !== focusId))
    .sort((a, b) => a.id - b.id);
}

export interface DrillLegend {
  entries: LegendEntry[];
  /** 초점 카테고리에 바로 든 자료 수(전체 보기에서는 0) */
  direct: number;
}

/** 범례: 전체면 맨 위 카테고리(서버 색), 초점이 있으면 바로 아래 카테고리(큰 순, 단계마다 새 색). 10개를 넘으면 9 + 기타. */
export function drillLegend(categories: GalaxyCategory[], focusId: number | null, otherName: string): DrillLegend {
  if (focusId === null) return { entries: buildLegend(categories, otherName), direct: 0 };
  const focus = categories.find((c) => c.id === focusId);
  const entries: LegendEntry[] = childCategories(categories, focusId)
    .map((c) => ({ key: `k${c.id}`, name: c.name, count: c.total_document_count, colorIndex: 0, categoryIds: descendantIdsOf(categories, c.id), categoryId: c.id as number | null }))
    .sort((a, b) => b.count - a.count || (a.categoryId as number) - (b.categoryId as number));
  const shown = entries.length > 10 ? entries.slice(0, 9) : entries;
  shown.forEach((e, i) => (e.colorIndex = i % 10));
  if (entries.length > 10) {
    const rest = entries.slice(9);
    const ids = new Set<number>();
    rest.forEach((e) => e.categoryIds.forEach((id) => ids.add(id)));
    shown.push({ key: "other", name: otherName, count: rest.reduce((s, e) => s + e.count, 0), colorIndex: 9, categoryIds: ids, categoryId: null });
  }
  return { entries: shown, direct: focus?.document_count ?? 0 };
}

/**
 * 초점 안의 별을 범례 색으로 다시 칠한 색 배열을 out 에 쓴다(바로 든 자료는 흰색, 바깥은 원래 색).
 * 초점이 바뀔 때 한 번만 부른다(매 프레임 부르지 않는다).
 */
export function recolorForFocus(model: StarModel, focusId: number, entries: readonly LegendEntry[], out: Float32Array): void {
  out.set(model.colors);
  const color = new Map<number, [number, number, number]>();
  for (const e of entries) {
    const rgb = hexToRgb(CATEGORY_COLORS[e.colorIndex % 10]);
    e.categoryIds.forEach((id) => color.set(id, rgb));
  }
  const direct = hexToRgb(DIRECT_COLOR);
  for (let i = 0; i < model.count; i++) {
    if (model.pending[i]) continue;
    const cid = model.categoryId[i];
    const rgb = cid === focusId ? direct : color.get(cid);
    if (rgb) out.set(rgb, i * 3);
  }
}

/** 초점 안(자기와 아래)의 처리 끝난 별 번호 */
export function starsInside(model: StarModel, ids: ReadonlySet<number>): number[] {
  const out: number[] = [];
  for (let i = 0; i < model.count; i++) if (!model.pending[i] && ids.has(model.categoryId[i])) out.push(i);
  return out;
}

/** 초점 밖 별 표시(1 = 흐리게). 처리 중 별도 밖으로 본다. */
export function outsideMask(model: StarModel, ids: ReadonlySet<number>): Uint8Array {
  const mask = new Uint8Array(model.count);
  for (let i = 0; i < model.count; i++) mask[i] = !model.pending[i] && ids.has(model.categoryId[i]) ? 0 : 1;
  return mask;
}

/** 카메라를 맞출 공: 카테고리 중심과 묶음 반지름 */
export function focusSphere(galaxy: Galaxy, focusId: number): { center: Vec3; radius: number } | null {
  const c = galaxy.categories.find((x) => x.id === focusId);
  return c ? { center: c.center, radius: c.radius } : null;
}

export function parseCategoryParam(search: string): number | null {
  const raw = new URLSearchParams(search).get("category");
  if (raw === null || !/^\d+$/.test(raw)) return null;
  const n = Number(raw);
  return n > 0 ? n : null;
}

/** ?category= 를 바꾼 새 search 문자열(다른 항목은 그대로). null 이면 지운다. */
export function withCategoryParam(search: string, id: number | null): string {
  const p = new URLSearchParams(search);
  if (id === null) p.delete("category");
  else p.set("category", String(id));
  const s = p.toString();
  return s ? `?${s}` : "";
}
