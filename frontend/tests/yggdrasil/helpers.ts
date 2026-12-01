import type { ActorKind, Commit, CommitAction, YggTree, YggTreeDocument } from "../../src/shared/api/types";

export function commit(docId: number, seq: number, total: number, extra: Partial<Commit> = {}): Commit {
  return {
    id: `${docId.toString(16).padStart(3, "0")}${seq.toString(16).padStart(4, "0")}`,
    document_id: docId,
    document_title: `Doc ${docId}`,
    seq,
    version_no: seq === 1 ? null : seq - 1,
    is_head: seq === total,
    at: new Date(Date.UTC(2026, 10, 1, 0, seq)).toISOString(),
    actor: { kind: "user", login_id: "owner" },
    action: seq === 1 ? "created" : "edited",
    fields: seq === 1 ? [] : ["body_markdown"],
    added_lines: 1,
    removed_lines: 1,
    has_original: true,
    restore_version_no: seq === total ? null : seq,
    document_language: null,
    recorded_at: null,
    note: null,
    ...extra,
  };
}

export function doc(id: number, commits: number, path: string[] = ["Cat"]): YggTreeDocument {
  return {
    document: { id, title: `Doc ${id}`, kind: "file", language: null, category_path: path },
    total_commits: commits,
    commits: Array.from({ length: commits }, (_, i) => commit(id, i + 1, commits)),
  };
}

export function tree(cats: { id: number; docs: number[]; commits?: number }[], objects = 10): YggTree {
  return {
    generated_at: "2026-12-01T00:00:00Z",
    total_documents: cats.reduce((n, c) => n + c.docs.length, 0),
    shown_documents: cats.reduce((n, c) => n + c.docs.length, 0),
    branches: cats.map((c) => ({ category: { id: c.id, name: `Cat ${c.id}`, color_index: c.id }, documents: c.docs.map((d) => doc(d, c.commits ?? 3)) })),
    storage: { objects, full_objects: 2, delta_objects: objects - 2, raw_bytes: 1000, stored_bytes: 300, saved_ratio: 0.7, deduplicated: 1, originals: { files: 1, bytes: 10 } },
  };
}

export function withActor(kind: ActorKind, action: CommitAction): Pick<Commit, "actor" | "action"> {
  return { actor: { kind, login_id: kind === "ai" ? "owner" : "owner" }, action };
}
