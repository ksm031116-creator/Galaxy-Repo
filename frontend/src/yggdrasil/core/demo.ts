// ?demo=N: 성능 시험용 가짜 나무. 자료 N 개, 변경은 자료마다 5~25개(평균 15)로 N=200 이면 약 3,000 개. 서버를 부르지 않는다.
import { ApiError } from "../../shared/api/client";
import type { ActorKind, Api, Commit, CommitAction, YggTree } from "../../shared/api/types";
import { hash01 } from "./layout";

const CATEGORIES = ["Marketing", "Science", "Law", "Design", "Finance", "Health", "Travel", "Code"];

export function createDemoTree(documents: number): YggTree {
  const n = Math.max(1, Math.min(documents, 200));
  const cats = CATEGORIES.slice(0, Math.min(CATEGORIES.length, Math.max(1, Math.ceil(n / 25))));
  const branches = cats.map((name, i) => ({ category: { id: i + 1, name, color_index: i }, documents: [] as YggTree["branches"][number]["documents"] }));
  let total = 0;
  let objects = 0;
  for (let id = 1; id <= n; id++) {
    const b = branches[id % branches.length];
    const count = 5 + Math.floor(hash01(id, 90) * 21);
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
    total += count;
    objects += count;
    b.documents.push({ document: { id, title: `Document ${id}`, kind: "file", language: null, category_path: [b.category.name] }, total_commits: count, commits });
  }
  void total;
  return {
    generated_at: new Date(Date.UTC(2026, 10, 30)).toISOString(),
    total_documents: n,
    shown_documents: n,
    branches,
    storage: { objects, full_objects: Math.ceil(objects / 10), delta_objects: objects - Math.ceil(objects / 10), raw_bytes: objects * 4000, stored_bytes: objects * 700, saved_ratio: 0.825, deduplicated: 12, originals: { files: n, bytes: n * 90000 } },
  };
}

/** ?demo 모드용 가짜 창구: 같은 가짜 나무로 목록·차이·저장 공간까지 답한다. 서버를 부르지 않는다. */
export function createDemoMethods(documents: number): Pick<Api, "getYggOverview" | "getYggTree" |"getYggLog" | "getYggDiff" | "getYggStorage" | "restoreVersion" | "revisionOriginalUrl" | "listCategories"> {
  const tree = createDemoTree(documents);
  const all = tree.branches.flatMap((b) => b.documents.flatMap((d) => d.commits)).sort((a, b) => b.at.localeCompare(a.at) || b.seq - a.seq);
  const branchOf = (categoryId: number) => {
    const b = tree.branches.find((x) => x.category.id === categoryId);
    if (!b) throw new ApiError(404, "category.not_found");
    return b;
  };
  return {
    // 첫 화면: 데모의 카테고리는 한 단계뿐이라 맨 위 카테고리가 저마다 구슬 하나가 된다
    getYggOverview: async () => ({
      generated_at: tree.generated_at,
      categories: tree.branches.map((b) => ({ id: b.category.id, parent_id: null, name: b.category.name, color_index: b.category.color_index, documents: b.documents.length, commits: b.documents.reduce((n, d) => n + d.total_commits, 0) })),
    }),
    // 데모의 카테고리는 한 단계뿐이라, 고르면 그 가지 하나만 남는다(서버 규칙: 바로 든 자료는 그 카테고리 가지)
    getYggTree: async (q = {}) => {
      if (q.category_id === undefined) return tree;
      const b = branchOf(q.category_id);
      return { ...tree, total_documents: b.documents.length, shown_documents: b.documents.length, branches: [b] };
    },
    listCategories: async () => ({
      items: tree.branches.map((b) => ({ id: b.category.id, parent_id: null, name: b.category.name, description: null, depth: 1, color_index: b.category.color_index, document_count: b.documents.length, is_new: false, is_uncategorized: false })),
    }),
    getYggStorage: async () => tree.storage,
    getYggLog: async (q = {}) => {
      const inside = q.category_id === undefined ? null : new Set(branchOf(q.category_id).documents.map((d) => d.document.id));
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
