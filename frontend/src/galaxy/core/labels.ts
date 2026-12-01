// 줌 단계별 이름표 고르기(FR42)와 범례 만들기. 화면 좌표는 picking.projectPoints 의 결과(x, y, w)를 받는다.
import { descendantIdsOf } from "./tree";
import type { GalaxyCategory, GalaxyLabel } from "./types";

export type LabelLevel = "far" | "mid" | "near";

/** ratio = 지금 카메라 거리 / 전체가 들어오는 거리 */
export function labelLevel(ratio: number): LabelLevel {
  if (ratio >= 0.55) return "far";
  if (ratio >= 0.22) return "mid";
  return "near";
}

export function truncateTitle(title: string, max = 24): string {
  const chars = Array.from(title);
  return chars.length > max ? chars.slice(0, max).join("") + "…" : title;
}

const FONT = 12;
const HEIGHT = 18;

function labelWidth(text: string, bold: boolean): number {
  let w = 14;
  for (const ch of text) w += (ch.charCodeAt(0) > 0x2e80 ? 1 : 0.6) * FONT * (bold ? 1.1 : 1);
  return w;
}

/** 초점 카테고리 안에서 보여 줄 이름표의 범위(FR118). 없으면 전체 보기의 줌 단계 규칙을 쓴다. */
export interface LabelScope {
  /** 이름표를 붙일 카테고리(초점의 바로 아래). 가까이 가면 그 아래 단계도 붙는다. */
  categoryIds: ReadonlySet<number>;
  /** 이름표에 쓸 자료 수(아래까지 합친 수) */
  counts: ReadonlyMap<number, number>;
  /** 별이 적으면(STAR_TITLE_LIMIT 이하) 제목을 모두 이름표 후보로 넣을 별 번호. 많으면 null. */
  starIndices: readonly number[] | null;
}

export interface LabelInput {
  level: LabelLevel;
  scope?: LabelScope | null;
  categories: GalaxyCategory[];
  catScreen: Float32Array; // 카테고리 중심의 화면 좌표(3칸씩)
  stars: ReadonlyArray<{ document_id: number; title: string }>;
  starScreen: Float32Array;
  view: { width: number; height: number };
  selected: number; // 선택된 별 번호, 없으면 -1
  maxStarLabels?: number;
  maxLabels?: number;
}

interface Candidate {
  label: GalaxyLabel;
  priority: number;
  w: number;
}

export function selectLabels(input: LabelInput): GalaxyLabel[] {
  const { level, categories, catScreen, stars, starScreen, view } = input;
  const maxStar = input.maxStarLabels ?? 20;
  const maxTotal = input.maxLabels ?? (input.scope?.starIndices ? 70 : 40);
  const inView = (x: number, y: number, w: number) => w > 0 && x >= 0 && x <= view.width && y >= 0 && y <= view.height;
  const cands: Candidate[] = [];

  if (input.selected >= 0 && input.selected < stars.length) {
    const o = input.selected * 3;
    if (inView(starScreen[o], starScreen[o + 1], starScreen[o + 2])) {
      const text = truncateTitle(stars[input.selected].title);
      cands.push({
        label: { key: `s${stars[input.selected].document_id}`, text, x: starScreen[o], y: starScreen[o + 1], kind: "star", depth: 0, selected: true },
        priority: 1000,
        w: labelWidth(text, false),
      });
    }
  }

  const scope = input.scope ?? null;
  const totals = new Map<number, number>();
  if (!scope) {
    for (const c of categories) {
      if (c.parent_id === null) {
        let t = 0;
        for (const id of descendantIdsOf(categories, c.id)) t += categories.find((x) => x.id === id)?.document_count ?? 0;
        totals.set(c.id, t);
      }
    }
  }
  categories.forEach((c, i) => {
    // 초점이 있으면 바로 아래 카테고리(맨 위 단계처럼), 가까이 가면 그 아래 단계까지
    const top = scope ? scope.categoryIds.has(c.id) : c.parent_id === null;
    const second = scope ? c.parent_id !== null && scope.categoryIds.has(c.parent_id) : true;
    if (!top && (level === "far" || !second)) return;
    const o = i * 3;
    if (!inView(catScreen[o], catScreen[o + 1], catScreen[o + 2])) return;
    const count = scope ? (scope.counts.get(c.id) ?? c.document_count) : top ? totals.get(c.id) : c.document_count;
    const text = `${c.name} · ${count}`;
    cands.push({
      label: { key: `c${c.id}`, text, x: catScreen[o], y: catScreen[o + 1], kind: "category", depth: top ? 0 : 1, categoryId: c.id },
      priority: top ? 400 : 300,
      w: labelWidth(text, top),
    });
  });

  // 묶음의 별이 적으면 제목을 모두 후보로(겹치면 아래 겹침 검사가 줄인다)
  for (const i of scope?.starIndices ?? []) {
    if (i === input.selected || i < 0 || i >= stars.length) continue;
    const o = i * 3;
    if (!inView(starScreen[o], starScreen[o + 1], starScreen[o + 2])) continue;
    const text = truncateTitle(stars[i].title);
    cands.push({
      label: { key: `s${stars[i].document_id}`, text, x: starScreen[o], y: starScreen[o + 1], kind: "star", depth: 0 },
      priority: 250,
      w: labelWidth(text, false),
    });
  }

  // 초점 묶음의 제목을 이미 모두 넣었으면 가까운 별(바깥 별이 섞인다)은 더하지 않는다
  if (level === "near" && !scope?.starIndices) {
    const cx = view.width / 2;
    const cy = view.height / 2;
    const order: Array<{ i: number; d: number }> = [];
    for (let i = 0; i < stars.length; i++) {
      if (i === input.selected) continue;
      const o = i * 3;
      if (!inView(starScreen[o], starScreen[o + 1], starScreen[o + 2])) continue;
      order.push({ i, d: (starScreen[o] - cx) ** 2 + (starScreen[o + 1] - cy) ** 2 });
    }
    order.sort((a, b) => a.d - b.d);
    for (let k = 0; k < Math.min(maxStar, order.length); k++) {
      const i = order[k].i;
      const text = truncateTitle(stars[i].title);
      cands.push({
        label: { key: `s${stars[i].document_id}`, text, x: starScreen[i * 3], y: starScreen[i * 3 + 1], kind: "star", depth: 0 },
        priority: 200 - k,
        w: labelWidth(text, false),
      });
    }
  }

  cands.sort((a, b) => b.priority - a.priority);
  const placed: Candidate[] = [];
  for (const c of cands) {
    if (placed.length >= maxTotal) break;
    const l = c.label.x - c.w / 2;
    const t = c.label.y - HEIGHT;
    const clash = placed.some((p) => {
      const pl = p.label.x - p.w / 2;
      const pt = p.label.y - HEIGHT;
      return l < pl + p.w && l + c.w > pl && t < pt + HEIGHT && t + HEIGHT > pt;
    });
    if (!clash) placed.push(c);
  }
  return placed.map((p) => p.label);
}

export interface LegendEntry {
  key: string;
  name: string;
  count: number;
  colorIndex: number;
  categoryIds: Set<number>;
  /** 눌러서 들어갈 카테고리. "기타"는 null */
  categoryId: number | null;
}

/** 최상위 카테고리를 큰 순서로. 10개를 넘으면 큰 9개 + "기타"(10번째 색). */
export function buildLegend(categories: GalaxyCategory[], otherName: string): LegendEntry[] {
  const entries: LegendEntry[] = categories
    .filter((c) => c.parent_id === null)
    .map((c) => {
      const ids = descendantIdsOf(categories, c.id);
      const count = categories.filter((x) => ids.has(x.id)).reduce((s, x) => s + x.document_count, 0);
      return { key: `k${c.id}`, name: c.name, count, colorIndex: (c.color_index ?? 8) % 10, categoryIds: ids, categoryId: c.id as number | null };
    })
    .sort((a, b) => b.count - a.count || a.key.localeCompare(b.key));
  if (entries.length <= 10) return entries;
  const rest = entries.slice(9);
  const ids = new Set<number>();
  rest.forEach((e) => e.categoryIds.forEach((id) => ids.add(id)));
  return [...entries.slice(0, 9), { key: "other", name: otherName, count: rest.reduce((s, e) => s + e.count, 0), colorIndex: 9, categoryIds: ids, categoryId: null }];
}
