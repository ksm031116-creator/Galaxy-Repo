// 가지 화면의 카테고리 구조(순수 계산): GET /api/yggdrasil/overview 만으로 정한다(자료에 기대지 않는다).
// 고른 카테고리 X 의 곁가지(바로 아래 카테고리), 마지막 단계인지, X 에 바로 든 자료 수, 그리고 원가지가 들어오는 방향.
// 방향의 연결: 맨 위 카테고리는 첫 화면에서 그 큰 가지가 뻗은 쪽, 그 아래 단계는 부모의 가지 화면에서 그 곁가지가 뻗은 방향.
import type { YggOverviewCategory, YggTreeQuery } from "../../shared/api/types";
import { boughHeadings, ENTRY_LIMIT, SMALL_DOCS, BIG_DOCS, type SceneInput, type SceneKidInput } from "./layout";
import { topAngles } from "./overviewTree";

export interface SceneKid extends SceneKidInput {
  documents: number;
}

export interface BranchScene extends SceneInput {
  name: string;
  commits: number;
  documents: number;
  /** 맨 위 조상의 color_index(첫 화면에서 이 가지가 받은 색) */
  colorIndex: number;
  /** 곁가지 없이 자료만(마지막 단계) */
  final: boolean;
  kids: SceneKid[];
  directDocuments: number;
  /** 맨 위부터 X 까지의 번호 */
  path: number[];
}

const DEG = Math.PI / 180;
const ENTRY = ENTRY_LIMIT * DEG;

/** 맨 위 카테고리 가지의 방향: 첫 화면에서 뻗은 쪽으로, 54~64° 기울여 아래 구석에서 들어오게(가로로 넓은 칸을 채우게 많이 눕힌다) */
function topHeading(angle: number): number {
  const side = angle > 1e-6 ? 1 : -1;
  return side * Math.max(54 * DEG, Math.min(64 * DEG, Math.abs(angle) + 30 * DEG));
}

/** 카테고리 하나의 가지 화면 구조. 모르는 카테고리이거나 자료가 없으면 null */
export function branchScene(categories: YggOverviewCategory[], id: number): BranchScene | null {
  const live = categories.filter((c) => c.documents > 0);
  const byId = new Map(live.map((c) => [c.id, c]));
  const x = byId.get(id);
  if (!x) return null;
  const parentOf = (c: YggOverviewCategory) => (c.parent_id !== null && byId.has(c.parent_id) ? byId.get(c.parent_id)! : null);
  const path: YggOverviewCategory[] = [];
  const seen = new Set<number>();
  for (let c: YggOverviewCategory | null = x; c && !seen.has(c.id); c = parentOf(c)) {
    seen.add(c.id);
    path.unshift(c);
  }
  const kidsOf = (pid: number) => live.filter((c) => c.parent_id === pid).sort((a, b) => b.commits - a.commits || a.id - b.id);
  const raw = (c: YggOverviewCategory, heading: number): BranchScene => {
    const kids = kidsOf(c.id).map((k) => ({ id: k.id, name: k.name, commits: k.commits, documents: k.documents, grand: kidsOf(k.id).map((g) => g.name) }));
    return {
      id: c.id,
      name: c.name,
      commits: c.commits,
      documents: c.documents,
      colorIndex: path[0].color_index,
      heading,
      final: kids.length === 0,
      kids,
      directDocuments: Math.max(0, c.documents - kids.reduce((s, k) => s + k.documents, 0)),
      directCommits: Math.max(0, c.commits - kids.reduce((s, k) => s + k.commits, 0)),
      path: [],
    };
  };
  let heading = topHeading(topAngles(categories).get(path[0].id) ?? 0);
  let scene = raw(path[0], heading);
  for (let i = 1; i < path.length; i++) {
    const h = boughHeadings(scene).get(path[i].id) ?? 0;
    heading = Math.max(-ENTRY, Math.min(ENTRY, h));
    scene = raw(path[i], heading);
  }
  scene.path = path.map((c) => c.id);
  return scene;
}

/** 이 가지 화면에 그릴 자료를 청하는 조건. 그릴 자료가 없으면(예: 맨 위 카테고리에 바로 든 자료도 마지막 단계 곁가지도 없을 때) null */
export function sceneQuery(scene: BranchScene): YggTreeQuery | null {
  if (scene.final) return { direct_category_ids: [scene.id], max_per_category: BIG_DOCS };
  const ids = [...(scene.directDocuments > 0 ? [scene.id] : []), ...scene.kids.filter((k) => k.grand.length === 0).map((k) => k.id)];
  return ids.length ? { direct_category_ids: ids.slice(0, 50), max_per_category: SMALL_DOCS } : null;
}
