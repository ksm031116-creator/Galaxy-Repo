// ?demo=N: 시험용 가짜 나무. 자료 N 개, 변경은 자료마다 5~25개(평균 15). 서버를 부르지 않는다.
// 가지 확대 화면을 볼 때는 주소에 &boughs=K(맨 위 카테고리 하나 아래 카테고리 K 개, 1~11), &levels=3(한 단계 더 아래),
// &commits=6-40(자료마다 변경 수 범위)을 붙이고 &category=1 로 들어간다. 예: /yggdrasil?demo=80&boughs=5&levels=3&category=1
import { ApiError } from "../../shared/api/client";
import type { ActorKind, Api, Category, Commit, CommitAction, YggTree, YggTreeDocument } from "../../shared/api/types";
import { hash01 } from "./layout";

const CATEGORIES = ["Marketing", "Science", "Law", "Design", "Finance", "Health", "Travel", "Code"];
const SUBS = ["Papers", "Code", "Notes", "Meetings", "Slides", "Survey", "Drafts", "Final", "Data", "Scripts", "Archive"];
const SUBSUBS = ["2025", "2026", "Old"];

export interface DemoShape {
  /** 맨 위 카테고리 수. 없으면 boughs 가 있을 때 1, 아니면 자료 25개마다 하나(최대 8) */
  tops?: number;
  /** 맨 위 카테고리마다 아래 카테고리 수(1~11). 없으면 아래 카테고리가 없다 */
  boughs?: number;
  /** 카테고리 단계(맨 위 포함). 3 이면 아래 카테고리의 자료 절반쯤이 한 단계 더 아래에 든다 */
  levels?: number;
  /** 자료마다 변경 수 범위 */
  commits?: [number, number];
}

/** 주소의 boughs·levels·commits·tops 읽기 */
export function parseDemoShape(search: string): DemoShape {
  const q = new URLSearchParams(search);
  const int = (k: string) => {
    const v = Number(q.get(k));
    return q.get(k) !== null && Number.isInteger(v) && v > 0 ? v : undefined;
  };
  const range = /^(\d+)-(\d+)$/.exec(q.get("commits") ?? "");
  const lo = range ? Math.max(1, Number(range[1])) : 0;
  return { tops: int("tops"), boughs: int("boughs"), levels: int("levels"), commits: range ? [lo, Math.max(lo, Number(range[2]))] : undefined };
}

type Ref = { id: number; name: string };

function build(documents: number, shape: DemoShape) {
  const n = Math.max(1, Math.min(documents, 200));
  const subCount = shape.boughs === undefined ? 0 : Math.max(1, Math.min(SUBS.length, shape.boughs));
  const tops = Math.max(1, Math.min(CATEGORIES.length, shape.tops ?? (subCount ? 1 : Math.ceil(n / 25))));
  const deep = subCount > 0 && (shape.levels ?? 2) >= 3;
  const [lo, hi] = shape.commits ?? [5, 25];
  const cats: Category[] = [];
  const add = (id: number, parent: number | null, name: string, depth: number, color: number) =>
    cats.push({ id, parent_id: parent, name, description: null, depth, color_index: color, document_count: 0, is_new: false, is_uncategorized: false });
  for (let i = 0; i < tops; i++) {
    add(i + 1, null, CATEGORIES[i], 1, i);
    for (let j = 0; j < subCount; j++) {
      add(100 + i * 20 + j, i + 1, SUBS[j], 2, i);
      if (deep) for (let q = 0; q < SUBSUBS.length; q++) add(1000 + i * 100 + j * 5 + q, 100 + i * 20 + j, SUBSUBS[q], 3, i);
    }
  }
  const docs: Array<{ doc: YggTreeDocument; chain: Ref[] }> = [];
  let objects = 0;
  for (let id = 1; id <= n; id++) {
    const top = id % tops;
    const chain: Ref[] = [{ id: top + 1, name: CATEGORIES[top] }];
    if (subCount) {
      // 실제 자료처럼 첫 아래 카테고리에 몰린다
      const j = hash01(id, 92) < 0.4 ? 0 : Math.floor(hash01(id, 93) * subCount);
      chain.push({ id: 100 + top * 20 + j, name: SUBS[j] });
      const r = hash01(id, 94);
      if (deep && r >= 0.5) {
        const q = r < 0.75 ? 0 : r < 0.9 ? 1 : 2;
        chain.push({ id: 1000 + top * 100 + j * 5 + q, name: SUBSUBS[q] });
      }
    }
    const count = lo + Math.floor(hash01(id, 90) * (hi - lo + 1));
    const commits: Commit[] = [];
    for (let seq = 1; seq <= count; seq++) {
      const r = hash01(id * 131 + seq, 91);
      const action: CommitAction = seq === 1 ? "created" : r < 0.1 ? "restored" : r < 0.4 ? "analyzed" : "edited";
      const kind: ActorKind = action === "analyzed" ? "ai" : "user";
      const imported = id % 7 === 0 && action === "edited"; // 가져온 이력처럼 원래 시각과 메모가 있는 변경
      commits.push({
        id: (id * 4099 + seq * 7919).toString(16).padStart(7, "0").slice(-7),
        document_id: id,
        document_title: `Document ${id}`,
        seq,
        version_no: seq === 1 ? null : seq - 1,
        is_head: seq === count,
        at: imported ? new Date(Date.UTC(2026, 7, 15) + (id * 50 + seq) * 3_600_000).toISOString() : new Date(Date.UTC(2026, 10, 1) + (id * 50 + seq) * 3_600_000).toISOString(),
        recorded_at: imported ? new Date(Date.UTC(2026, 10, 1) + (id * 50 + seq) * 3_600_000).toISOString() : null,
        note: imported ? `lab/doc_${id}_fix${seq}.py` : null,
        actor: { kind, login_id: kind === "ai" ? "owner" : "owner" },
        action,
        fields: action === "created" ? [] : ["body_markdown"],
        added_lines: 1,
        removed_lines: 1,
        has_original: true,
        restore_version_no: seq === count ? null : seq,
        document_language: null,
      });
    }
    objects += count;
    docs.push({ doc: { document: { id, title: `Document ${id}`, kind: "file", language: null, category_path: chain.map((c) => c.name) }, total_commits: count, commits }, chain });
  }
  for (const c of cats) c.document_count = docs.filter((d) => d.chain.some((x) => x.id === c.id)).length;
  const storage: YggTree["storage"] = { objects, full_objects: Math.ceil(objects / 10), delta_objects: objects - Math.ceil(objects / 10), raw_bytes: objects * 4000, stored_bytes: objects * 700, saved_ratio: 0.825, deduplicated: 12, originals: { files: n, bytes: n * 90000 } };

  /** 서버 규칙: 고르지 않으면 큰 가지는 맨 위 카테고리, 고르면 그 바로 아래 카테고리(바로 든 자료는 그 카테고리 가지) */
  const treeFor = (anchor?: number): YggTree => {
    const inside = anchor === undefined ? docs : docs.filter((d) => d.chain.some((c) => c.id === anchor));
    const byCat = new Map<number, YggTree["branches"][number]>();
    for (const d of inside) {
      const at = anchor === undefined ? -1 : d.chain.findIndex((c) => c.id === anchor);
      const ref = anchor === undefined ? d.chain[0] : d.chain[Math.min(at + 1, d.chain.length - 1)];
      let b = byCat.get(ref.id);
      if (!b) {
        b = { category: { id: ref.id, name: ref.name, color_index: cats.find((c) => c.id === ref.id)!.color_index }, documents: [] };
        byCat.set(ref.id, b);
      }
      b.documents.push(d.doc);
    }
    const branches = [...byCat.values()].sort((a, b) => a.category.id - b.category.id);
    return { generated_at: new Date(Date.UTC(2026, 10, 30)).toISOString(), total_documents: inside.length, shown_documents: inside.length, branches, storage };
  };
  /** 가지 화면: 그 카테고리들에 바로 든 자료만, 카테고리마다 변경이 많은 순으로 per 개 */
  const directFor = (ids: number[], per: number): YggTree => {
    const want = [...new Set(ids.slice(0, 50))].sort((a, b) => a - b);
    let total = 0;
    const branches: YggTree["branches"] = [];
    for (const id of want) {
      const cat = cats.find((c) => c.id === id);
      const inside = docs.filter((d) => d.chain[d.chain.length - 1].id === id);
      total += inside.length;
      if (!cat || !inside.length) continue;
      const shown = [...inside].sort((a, b) => b.doc.total_commits - a.doc.total_commits || a.doc.document.id - b.doc.document.id).slice(0, Math.max(1, Math.min(80, per)));
      branches.push({ category: { id, name: cat.name, color_index: cat.color_index }, documents: shown.map((d) => d.doc) });
    }
    return { generated_at: new Date(Date.UTC(2026, 10, 30)).toISOString(), total_documents: total, shown_documents: branches.reduce((n, b) => n + b.documents.length, 0), branches, storage };
  };
  return { cats, docs, treeFor, directFor, storage };
}

export function createDemoTree(documents: number, shape: DemoShape = {}): YggTree {
  return build(documents, shape).treeFor();
}

/** ?demo 모드용 가짜 창구: 같은 가짜 나무로 목록·차이·저장 공간까지 답한다. 서버를 부르지 않는다. */
export function createDemoMethods(
  documents: number,
  shape: DemoShape = typeof window === "undefined" ? {} : parseDemoShape(window.location.search),
): Pick<Api, "getYggOverview" | "getYggTree" | "getYggLog" | "getYggDiff" | "getYggStorage" | "restoreVersion" | "revisionOriginalUrl" | "listCategories"> {
  const { cats, docs, treeFor, directFor, storage } = build(documents, shape);
  const all = docs.flatMap((d) => d.doc.commits).sort((a, b) => b.at.localeCompare(a.at) || b.seq - a.seq);
  const known = (categoryId: number) => {
    if (!cats.some((c) => c.id === categoryId)) throw new ApiError(404, "category.not_found");
  };
  return {
    // 첫 화면: 카테고리마다 아래 카테고리까지 합친 자료 수와 변경 수(서버의 GET /api/yggdrasil/overview 와 같은 규칙)
    getYggOverview: async () => ({
      generated_at: treeFor(undefined).generated_at,
      categories: cats.map((c) => {
        const inside = docs.filter((d) => d.chain.some((x) => x.id === c.id));
        return { id: c.id, parent_id: c.parent_id, name: c.name, color_index: c.color_index, documents: inside.length, commits: inside.reduce((n, d) => n + d.doc.total_commits, 0) };
      }),
    }),
    getYggTree: async (q = {}) => {
      if (q.direct_category_ids) return directFor(q.direct_category_ids, q.max_per_category ?? 12);
      if (q.category_id !== undefined) known(q.category_id);
      return treeFor(q.category_id);
    },
    listCategories: async () => ({ items: cats.map((c) => ({ ...c })) }),
    getYggStorage: async () => storage,
    getYggLog: async (q = {}) => {
      let inside: Set<number> | null = null;
      if (q.category_id !== undefined) {
        known(q.category_id);
        inside = new Set(docs.filter((d) => d.chain.some((c) => c.id === q.category_id)).map((d) => d.doc.document.id));
      }
      const rows = all.filter((c) => (q.document_id === undefined || c.document_id === q.document_id) && (!inside || inside.has(c.document_id)) && (!q.actor || c.actor.kind === q.actor));
      const start = q.cursor ? Number(q.cursor) : 0;
      const end = start + (q.limit ?? 50);
      return { items: rows.slice(start, end), next_cursor: end < rows.length ? String(end) : null };
    },
    getYggDiff: async (q) => {
      const to = all.find((c) => c.id === q.to && c.document_id === q.document_id);
      if (!to) throw new ApiError(404, "commit.not_found");
      const line = (op: " " | "-" | "+", n: number, text: string) => ({ op, old_no: op === "+" ? null : n, new_no: op === "-" ? null : n, text });
      return {
        document_id: to.document_id,
        from: null,
        to,
        fields: [],
        body: { comparable: true, added: 1, removed: 1, truncated: false, old_total_lines: 3, new_total_lines: 3, hunks: [{ old_start: 1, old_lines: 3, new_start: 1, new_lines: 3, lines: [line(" ", 1, "demo line"), line("-", 2, "before"), line("+", 2, "after"), line(" ", 3, "demo line")] }] },
      };
    },
    restoreVersion: async () => {
      throw new ApiError(400, "request.invalid");
    },
    revisionOriginalUrl: () => "#",
  };
}

/** 주소의 ?demo=N 읽기. 없거나 잘못되면 null */
export function parseDemo(search: string): number | null {
  const v = new URLSearchParams(search).get("demo");
  if (!v) return null;
  const n = Number(v);
  return Number.isInteger(n) && n > 0 ? Math.min(n, 200) : null;
}
