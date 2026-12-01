import { describe, expect, it } from "vitest";
import { ApiError } from "../../src/shared/api/client";
import { FakeApi } from "../../src/shared/api/fake";

async function edited() {
  const api = new FakeApi();
  const mkt = api.addCategory({ name: "Marketing" });
  const d = api.seedDocument({ title: "Plan", category_id: mkt.id, body_markdown: "a\nb\nc\nd", keywords: ["x"] });
  await api.updateDocument(d.id, { row_version: d.row_version, body_markdown: "a\nB\nc\nd", title: "Plan 2" });
  return { api, d };
}

describe("fake Yggdrasil API follows the contract", () => {
  it("makes a created commit for every document and one more per change", async () => {
    const { api, d } = await edited();
    const log = await api.getYggLog({ document_id: d.id });
    expect(log.items.map((c) => c.action)).toEqual(["edited", "created"]); // 최근 것부터
    const [head, first] = log.items;
    expect(head).toMatchObject({ seq: 2, is_head: true, version_no: 1, document_title: "Plan 2", added_lines: 1, removed_lines: 1 });
    expect(head.fields.sort()).toEqual(["body_markdown", "title"]);
    expect(first).toMatchObject({ seq: 1, is_head: false, version_no: null });
    expect(head.id).toMatch(/^[0-9a-f]{7}$/);
    expect(head.actor).toEqual({ kind: "user", login_id: "owner" });
  });

  it("gives the same ids for the same history", async () => {
    const a = await edited();
    const b = await edited();
    expect((await a.api.getYggLog()).items.map((c) => c.id)).toEqual((await b.api.getYggLog()).items.map((c) => c.id));
  });

  it("filters the log by document, category and actor, and pages with next_cursor", async () => {
    const { api, d } = await edited();
    const sci = api.addCategory({ name: "Science" });
    const other = api.seedDocument({ title: "Other", category_id: sci.id });
    api.seedChangeSet("analyze", [other.id], (x) => void (x.summary = "new"));
    expect((await api.getYggLog({ actor: "ai" })).items.map((c) => c.document_id)).toEqual([other.id]);
    expect((await api.getYggLog({ category_id: sci.id })).items).toHaveLength(2);
    expect((await api.getYggLog({ document_id: d.id })).items).toHaveLength(2);
    const p1 = await api.getYggLog({ limit: 2 });
    expect(p1.items).toHaveLength(2);
    expect(p1.next_cursor).toBe("2");
    const p2 = await api.getYggLog({ limit: 2, cursor: p1.next_cursor! });
    expect(p2.items).toHaveLength(2);
    expect(p2.next_cursor).toBeNull();
    await expect(api.getYggLog({ cursor: "-4" })).rejects.toMatchObject({ code: "cursor.invalid" });
  });

  it("builds the tree by top-level category with commits oldest first", async () => {
    const { api } = await edited();
    const brand = api.addCategory({ name: "Brand", parent_id: 2, depth: 2 });
    api.seedDocument({ title: "Sub", category_id: brand.id });
    const tree = await api.getYggTree();
    expect(tree.total_documents).toBe(2);
    expect(tree.branches).toHaveLength(1);
    expect(tree.branches[0].category.name).toBe("Marketing");
    const docs = tree.branches[0].documents;
    expect(docs[0].commits.map((c) => c.seq)).toEqual([1, 2]);
    expect(docs[1].document.category_path).toEqual(["Marketing", "Brand"]);
    const limited = await api.getYggTree({ limit_per_document: 1, max_documents: 1 });
    expect(limited.shown_documents).toBe(1);
    expect(limited.total_documents).toBe(2);
    expect(limited.branches[0].documents[0].commits).toHaveLength(1);
    expect(limited.branches[0].documents[0].total_commits).toBeGreaterThanOrEqual(1);
  });

  it("computes the diff between commits from the stored versions", async () => {
    const { api, d } = await edited();
    const [head, first] = (await api.getYggLog({ document_id: d.id })).items;
    const diff = await api.getYggDiff({ document_id: d.id, to: head.id });
    expect(diff.from?.id).toBe(first.id);
    expect(diff.fields).toEqual([{ field: "title", before: "Plan", after: "Plan 2" }]);
    expect(diff.body).toMatchObject({ comparable: true, added: 1, removed: 1, truncated: false });
    expect(diff.body.hunks[0].lines.filter((l) => l.op !== " ").map((l) => `${l.op}${l.text}`)).toEqual(["-b", "+B"]);
    const firstDiff = await api.getYggDiff({ document_id: d.id, to: first.id });
    expect(firstDiff.from).toBeNull();
    expect(firstDiff.body.added).toBe(4);
    expect(firstDiff.body.removed).toBe(0);
    await expect(api.getYggDiff({ document_id: d.id, to: "nope" })).rejects.toBeInstanceOf(ApiError);
    await expect(api.getYggDiff({ document_id: d.id, to: "nope" })).rejects.toMatchObject({ code: "commit.not_found", status: 404 });
  });

  it("restoring a version adds a restored commit and the diff shows the way back", async () => {
    const { api, d } = await edited();
    const head = (await api.getYggLog({ document_id: d.id })).items[0];
    await api.restoreVersion(d.id, head.version_no!);
    const items = (await api.getYggLog({ document_id: d.id })).items;
    expect(items[0]).toMatchObject({ action: "restored", seq: 3, is_head: true });
    expect(items[1].is_head).toBe(false);
  });

  it("an AI change set is an AI commit and a revert is a reverted commit", async () => {
    const { api, d } = await edited();
    const cs = api.seedChangeSet("analyze", [d.id], (x) => void (x.summary = "AI summary"));
    expect((await api.getYggLog({ document_id: d.id })).items[0]).toMatchObject({ action: "analyzed", actor: { kind: "ai" } });
    await api.revertChangeSet(cs.id);
    expect((await api.getYggLog({ document_id: d.id })).items[0]).toMatchObject({ action: "reverted", actor: { kind: "user" } });
  });

  it("uploads a new revision, rejects an unchanged one, a duplicate and a too-large one", async () => {
    const api = new FakeApi();
    const d = api.seedDocument({ title: "Code", original_name: "main.py", size_bytes: 100, body_markdown: "```py\nx = 1\n```" });
    const o = api.seedDocument({ title: "Other", original_name: "other.py", size_bytes: 55 });
    const f = (name: string, size: number) => Object.defineProperty(new File(["x"], name), "size", { value: size });
    await expect(api.uploadRevision(d.id, f("main.py", 100))).rejects.toMatchObject({ status: 409, code: "revision.unchanged" });
    await expect(api.uploadRevision(d.id, f("other.py", 55))).rejects.toMatchObject({ status: 409, code: "document.duplicate" });
    await expect(api.uploadRevision(d.id, f("big.py", 101 * 1024 * 1024))).rejects.toMatchObject({ status: 413, code: "upload.too_large" });
    const res = await api.uploadRevision(d.id, f("main.py", 120));
    expect(res.id).toBe(d.id);
    expect(res.status).toBe("queued");
    const items = (await api.getYggLog({ document_id: d.id })).items;
    expect(items[0]).toMatchObject({ action: "revision_uploaded", has_original: true });
    expect(items[0].fields).toContain("original");
    expect((await api.listDocuments()).total).toBe(2); // 자료 수는 그대로
    void o;
    expect(api.revisionOriginalUrl(d.id, items[0].id)).toBe(`/api/documents/${d.id}/revisions/${items[0].id}/original`);
  });

  it("storage numbers change as versions are added", async () => {
    const { api, d } = await edited();
    const before = await api.getYggStorage();
    expect(before.raw_bytes).toBeGreaterThan(before.stored_bytes);
    expect(before.saved_ratio).toBeGreaterThan(0);
    await api.updateDocument(d.id, { row_version: (await api.getDocument(d.id)).row_version, body_markdown: "a\nB\nc\nd\ne" });
    const after = await api.getYggStorage();
    expect(after.raw_bytes).toBeGreaterThan(before.raw_bytes);
    expect(after.objects).toBeGreaterThan(before.objects);
    expect(after.objects).toBe(after.full_objects + after.delta_objects);
    expect((await api.getYggTree()).storage).toEqual(after);
  });
});
