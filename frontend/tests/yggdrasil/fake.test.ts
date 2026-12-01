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

  it("restore_version_no is the next commit's version_no and null on HEAD; restoring it gives the state right after that commit", async () => {
    const { api, d } = await edited();
    const [head, first] = (await api.getYggLog({ document_id: d.id })).items;
    expect(head.restore_version_no).toBeNull();
    expect(first.restore_version_no).toBe(head.version_no);
    await api.restoreVersion(d.id, first.restore_version_no!);
    const now = await api.getDocument(d.id);
    expect(now.title).toBe("Plan");
    expect(now.body_markdown).toBe("a\nb\nc\nd");
    const items = (await api.getYggLog({ document_id: d.id })).items;
    expect(items[0].restore_version_no).toBeNull();
    expect(items[1].restore_version_no).toBe(items[0].version_no);
    expect((await api.getYggTree()).branches[0].documents[0].commits.map((c) => c.restore_version_no)).toEqual([1, 2, null]);
  });

  it("document_language is set for code files (by the original's extension) and null otherwise, in the log, diff and tree", async () => {
    const api = new FakeApi();
    const code = api.seedDocument({ title: "tool", original_name: "tool.py", size_bytes: 10, body_markdown: "```python\nx = 1\n```" });
    const doc = api.seedDocument({ title: "report", original_name: "report.pdf", size_bytes: 10 });
    const memo = api.seedDocument({ title: "memo", kind: "memo", original_name: null, has_original: false, size_bytes: null });
    const lang = async (id: number) => (await api.getYggLog({ document_id: id })).items[0].document_language;
    expect(await lang(code.id)).toBe("python");
    expect(await lang(doc.id)).toBeNull();
    expect(await lang(memo.id)).toBeNull();
    const c = (await api.getYggLog({ document_id: code.id })).items[0];
    expect((await api.getYggDiff({ document_id: code.id, to: c.id })).to.document_language).toBe("python");
    const docs = (await api.getYggTree()).branches.flatMap((b) => b.documents);
    expect(docs.find((x) => x.document.id === code.id)!.document.language).toBe("python");
    expect(docs.find((x) => x.document.id === doc.id)!.document.language).toBeNull();
  });

  it("diff fields use the contract shapes: strings, keyword array, category path array, original object", async () => {
    const api = new FakeApi();
    const mkt = api.addCategory({ name: "Marketing" });
    const brand = api.addCategory({ name: "Brand", parent_id: mkt.id, depth: 2 });
    const d = api.seedDocument({ title: "Plan", category_id: mkt.id, keywords: ["x"], original_name: "plan.pdf", size_bytes: 2048 });
    const cur = await api.getDocument(d.id);
    await api.updateDocument(d.id, { row_version: cur.row_version, title: "Plan 2", summary: "S", keywords: ["x", "y"], category_id: brand.id });
    const f = (name: string, size: number) => Object.defineProperty(new File(["x"], name), "size", { value: size });
    await api.uploadRevision(d.id, f("plan2.pdf", 4096));
    const [rev, edit] = (await api.getYggLog({ document_id: d.id })).items;
    const byField = (diff: Awaited<ReturnType<typeof api.getYggDiff>>) => Object.fromEntries(diff.fields.map((x) => [x.field, x]));
    const e = byField(await api.getYggDiff({ document_id: d.id, to: edit.id }));
    expect(e.title).toMatchObject({ before: "Plan", after: "Plan 2" });
    expect(e.summary.after).toBe("S");
    expect(e.keywords).toMatchObject({ before: ["x"], after: ["x", "y"] });
    expect(e.category).toMatchObject({ before: ["Marketing"], after: ["Marketing", "Brand"] });
    expect(e.body_markdown).toBeUndefined();
    const r = byField(await api.getYggDiff({ document_id: d.id, to: rev.id }));
    expect(r.original.before).toEqual({ name: "plan.pdf", size_bytes: 2048, hash: expect.stringMatching(/^[0-9a-f]{12}$/) });
    expect(r.original.after).toEqual({ name: "plan2.pdf", size_bytes: 4096, hash: expect.stringMatching(/^[0-9a-f]{12}$/) });
  });

  it("the diff body carries old_total_lines and new_total_lines (0 when there is no text)", async () => {
    const { api, d } = await edited();
    const [head, first] = (await api.getYggLog({ document_id: d.id })).items;
    expect((await api.getYggDiff({ document_id: d.id, to: head.id })).body).toMatchObject({ old_total_lines: 4, new_total_lines: 4 });
    expect((await api.getYggDiff({ document_id: d.id, to: first.id })).body).toMatchObject({ old_total_lines: 0, new_total_lines: 4 });
    const memo = api.seedDocument({ title: "empty", kind: "memo", body_markdown: "", original_name: null, has_original: false });
    const c = (await api.getYggLog({ document_id: memo.id })).items[0];
    expect((await api.getYggDiff({ document_id: memo.id, to: c.id })).body).toMatchObject({ comparable: false, old_total_lines: 0, new_total_lines: 0 });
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
