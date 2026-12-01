// 가지 화면이 쓰는 나무 자료: "그 카테고리에 바로 든 자료만"(direct_category_ids) 과 카테고리마다 개수 제한(max_per_category).
// 진짜 서버 주소, 가짜 서버, ?demo 가 같은 규칙을 따른다.
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeApi } from "../../src/shared/api/fake";
import { httpApi } from "../../src/shared/api/http";
import { createDemoMethods } from "../../src/yggdrasil/core/demo";

afterEach(() => vi.unstubAllGlobals());

async function seed() {
  const api = new FakeApi();
  const res = api.addCategory({ name: "연구" });
  const fork = api.addCategory({ name: "자율 지게차", parent_id: res.id });
  const paper = api.addCategory({ name: "논문", parent_id: fork.id });
  const direct = api.seedDocument({ title: "Direct", category_id: fork.id, body_markdown: "a" });
  const busy = api.seedDocument({ title: "Busy", category_id: paper.id, body_markdown: "b" });
  for (let i = 0; i < 3; i++) await api.updateDocument(busy.id, { row_version: (await api.getDocument(busy.id)).row_version, body_markdown: `b${i}` });
  const calm = api.seedDocument({ title: "Calm", category_id: paper.id, body_markdown: "c" });
  return { api, res, fork, paper, direct, busy, calm };
}

describe("direct_category_ids: only documents directly in those categories", () => {
  it("joins the ids with commas in the real address", async () => {
    const fn = vi.fn(async () => Response.json({}));
    vi.stubGlobal("fetch", fn);
    await httpApi.getYggTree({ direct_category_ids: [12, 15, 18], max_per_category: 12 });
    expect((fn.mock.calls[0] as unknown as [string])[0]).toBe("/api/yggdrasil/tree?direct_category_ids=12%2C15%2C18&max_per_category=12");
  });

  it("fake: one branch per category with documents (the category itself), by id, without documents of sub categories", async () => {
    const { api, res, fork, paper, direct, busy, calm } = await seed();
    const t = await api.getYggTree({ direct_category_ids: [paper.id, fork.id, res.id] });
    expect(t.branches.map((b) => b.category.id)).toEqual([fork.id, paper.id]); // res 에는 바로 든 자료가 없다
    expect(t.branches[0].documents.map((d) => d.document.id)).toEqual([direct.id]);
    expect(t.branches[1].documents.map((d) => d.document.id).sort()).toEqual([busy.id, calm.id].sort());
    expect([t.total_documents, t.shown_documents]).toEqual([3, 3]);
  });

  it("fake: max_per_category keeps the documents with the most changes in each category", async () => {
    const { api, paper, busy } = await seed();
    const t = await api.getYggTree({ direct_category_ids: [paper.id], max_per_category: 1 });
    expect(t.branches[0].documents.map((d) => d.document.id)).toEqual([busy.id]);
    expect([t.total_documents, t.shown_documents]).toEqual([2, 1]);
  });

  it("demo answers the same rule", async () => {
    const demo = createDemoMethods(60, { tops: 1, boughs: 3, levels: 3 });
    const cats = (await demo.getYggOverview()).categories;
    const leafIds = cats.filter((c) => c.documents > 0 && !cats.some((k) => k.parent_id === c.id && k.documents > 0)).map((c) => c.id);
    const t = await demo.getYggTree({ direct_category_ids: leafIds, max_per_category: 2 });
    expect(t.branches.length).toBeGreaterThan(0);
    for (const b of t.branches) {
      expect(leafIds).toContain(b.category.id);
      expect(b.documents.length).toBeLessThanOrEqual(2);
      for (const d of b.documents) expect(d.document.category_path.at(-1)).toBe(cats.find((c) => c.id === b.category.id)!.name);
    }
    expect(t.shown_documents).toBe(t.branches.reduce((n, b) => n + b.documents.length, 0));
    expect(t.total_documents).toBeGreaterThanOrEqual(t.shown_documents);
  });
});
