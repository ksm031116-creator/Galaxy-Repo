// 나무 필터(FR106 보완): 카테고리 고르기가 나무에도 적용되고(?category=), 고르기 목록은 경로를 보여 주며,
// 자료가 잘리면 "변경이 많은 N개" 안내를 한다. 가짜 API·데모도 같은 규칙.
import "./slow";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router-dom";
import { AppProviders } from "../../src/app/App";
import { YggdrasilPage } from "../../src/yggdrasil/YggdrasilPage";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ko from "../../src/locales/ko/common.json";
import en from "../../src/locales/en/common.json";
import { ApiError } from "../../src/shared/api/client";
import { FakeApi } from "../../src/shared/api/fake";
import { createDemoMethods } from "../../src/yggdrasil/core/demo";
import { makeFake, renderApp } from "../helpers";

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };

beforeEach(() => {
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
  window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as unknown as typeof window.matchMedia;
});
afterEach(() => vi.restoreAllMocks());

/** 학습 › 생성형 AI › 기말 과제, 학습 › 다른 과목, 연구(빈 카테고리 하나 포함) */
async function seed() {
  const api = makeFake();
  const study = api.addCategory({ name: "학습" });
  const genai = api.addCategory({ name: "생성형 AI와 서비스개발", parent_id: study.id });
  const final = api.addCategory({ name: "기말 과제", parent_id: genai.id });
  const other = api.addCategory({ name: "다른 과목", parent_id: study.id });
  const research = api.addCategory({ name: "연구" });
  const empty = api.addCategory({ name: "빈 칸", parent_id: research.id });
  const busy = api.seedDocument({ title: "Busy", category_id: final.id, body_markdown: "a" });
  for (let i = 0; i < 3; i++) await api.updateDocument(busy.id, { row_version: (await api.getDocument(busy.id)).row_version, body_markdown: `a${i}` });
  const direct = api.seedDocument({ title: "Direct", category_id: genai.id, body_markdown: "b" });
  await api.updateDocument(direct.id, { row_version: direct.row_version, body_markdown: "b2" });
  const side = api.seedDocument({ title: "Side", category_id: other.id, body_markdown: "c" });
  const lab = api.seedDocument({ title: "Lab", category_id: research.id, body_markdown: "d" });
  return { api, study, genai, final, other, research, empty, busy, direct, side, lab };
}

async function open(api: FakeApi, path = "/yggdrasil") {
  renderApp(api, path);
  await screen.findByTestId("ygg-page");
  await screen.findByTestId(path.includes("category=") ? "ygg-canvas" : "ygg-overview");
  await screen.findAllByRole("button", { name: /^[0-9a-f]{7}/ });
}

const treeCalls = (api: FakeApi) => api.calls.filter((c) => c.method === "getYggTree").map((c) => c.args[0]);
/** 가지 화면의 곁가지 버튼 이름 */
const boughNames = () => screen.queryAllByTestId("ygg-bough").map((x) => x.getAttribute("title")!.split(" · ")[0]);

describe("fake API tree filter and selection", () => {
  it("keeps the documents with the most changes, then the most recently changed", async () => {
    const { api, busy, direct, lab } = await seed();
    const tree = await api.getYggTree({ max_documents: 2 });
    const shown = tree.branches.flatMap((b) => b.documents.map((d) => d.document.id)).sort((a, b) => a - b);
    expect(shown).toEqual([busy.id, direct.id].sort((a, b) => a - b));
    expect([tree.total_documents, tree.shown_documents]).toEqual([4, 2]);
    const three = await api.getYggTree({ max_documents: 3 });
    expect(three.branches.flatMap((b) => b.documents.map((d) => d.document.id))).toContain(lab.id); // 변경 1개끼리는 최근 것
  });

  it("uses the chosen category's children as branches and counts inside the filter", async () => {
    const { api, study, genai, final, other } = await seed();
    const t1 = await api.getYggTree({ category_id: study.id });
    expect(t1.branches.map((b) => [b.category.id, b.category.name])).toEqual([[genai.id, genai.name], [other.id, other.name]]);
    expect([t1.total_documents, t1.shown_documents]).toEqual([3, 3]);
    const t2 = await api.getYggTree({ category_id: genai.id });
    expect(t2.branches.map((b) => b.category.name).sort()).toEqual([final.name, genai.name].sort()); // 바로 든 자료는 그 카테고리 가지
    await expect(api.getYggTree({ category_id: 999 })).rejects.toMatchObject({ code: "category.not_found" });
    expect(new ApiError(404, "category.not_found").status).toBe(404);
  });

  it("demo answers the category filter too, without the server", async () => {
    const demo = createDemoMethods(60);
    const all = await demo.getYggTree();
    const first = all.branches[0].category;
    const one = await demo.getYggTree({ category_id: first.id });
    expect(one.branches).toHaveLength(1);
    expect(one.total_documents).toBe(all.branches[0].documents.length);
    const cats = (await demo.listCategories()).items;
    expect(cats.map((c) => c.id)).toContain(first.id);
  });
});

describe("Yggdrasil page tree filter", () => {
  it("picking a category reloads the tree for it and keeps it in the address", async () => {
    const { api, genai, final } = await seed();
    const Probe = () => <output data-testid="loc">{useLocation().search}</output>;
    const router = createMemoryRouter([{ path: "/yggdrasil", element: <><YggdrasilPage /><Probe /></> }], { initialEntries: ["/yggdrasil"] });
    render(<AppProviders api={api}><RouterProvider router={router} /></AppProviders>);
    await screen.findByTestId("ygg-overview"); // 첫 화면은 카테고리 나무
    await screen.findAllByRole("button", { name: /^[0-9a-f]{7}/ });
    expect(treeCalls(api)).toEqual([{ max_documents: 80 }]);
    await userEvent.selectOptions(screen.getByLabelText(ko.yggdrasil.log.filterCategory), String(genai.id));
    // 가지 화면: genai 에 바로 든 자료와 마지막 단계 곁가지(기말 과제)에 바로 든 자료만 청한다
    await waitFor(() => expect(treeCalls(api)).toContainEqual({ direct_category_ids: [genai.id, final.id], max_per_category: 12 }));
    await waitFor(() => expect(boughNames()).toEqual(["기말 과제"]));
    expect(screen.getByTestId("loc").textContent).toContain(`category=${genai.id}`);
    expect(api.calls.some((c) => c.method === "getYggLog" && (c.args[0] as { category_id?: number }).category_id === genai.id)).toBe(true);
  });

  it("opens with ?category= already applied to the tree and the log", async () => {
    const { api, other } = await seed();
    await open(api, `/yggdrasil?category=${other.id}`);
    expect(treeCalls(api)).toEqual([{ direct_category_ids: [other.id], max_per_category: 80 }]);
    expect(screen.getByLabelText(ko.yggdrasil.log.filterCategory)).toHaveValue(String(other.id));
    expect(boughNames()).toEqual([]); // 마지막 단계: 곁가지 없이 자료만
    expect(screen.getByTestId("ygg-branch-title")).toHaveTextContent("다른 과목");
  });

  it("lists every category with documents as a path, including sub-categories", async () => {
    const { api, final, empty } = await seed();
    await open(api);
    const select = screen.getByLabelText(ko.yggdrasil.log.filterCategory);
    const labels = within(select).getAllByRole("option").map((o) => o.textContent);
    expect(labels).toContain("학습 › 생성형 AI와 서비스개발 › 기말 과제");
    expect(labels).toContain("학습 › 다른 과목");
    expect(labels).toContain("연구");
    expect(within(select).queryByRole("option", { name: /빈 칸/ })).toBeNull(); // 자료가 없는 카테고리는 뺀다
    expect(within(select).getByRole("option", { name: "학습 › 생성형 AI와 서비스개발 › 기말 과제" })).toHaveValue(String(final.id));
    void empty;
  });

  // 버그: 가지 화면의 나무 자료에는 X 와 마지막 단계 곁가지에 바로 든 자료만 있어(곁가지가 모두 구슬이면 0개) 자료 고르기 칸이
  // 비거나 일부만 보였다. 목록은 카테고리 아래 전체의 변경을 보여 줘서 둘이 어긋났다
  it("가지 화면의 자료 고르기는 불러온 변경 목록에 나온 자료까지 모두 보여 주고, 고른 자료가 그대로 남는다", async () => {
    const { api, study, busy, direct, side } = await seed();
    await open(api, `/yggdrasil?category=${study.id}`);
    const select = screen.getByLabelText(ko.yggdrasil.log.filterDocument);
    const ids = () => within(select).getAllByRole("option").map((o) => (o as HTMLOptionElement).value).filter(Boolean).map(Number).sort((a, b) => a - b);
    await waitFor(() => expect(ids()).toEqual([busy.id, direct.id, side.id].sort((a, b) => a - b)));
    expect(within(select).getByRole("option", { name: "Busy" })).toBeInTheDocument();
    await userEvent.selectOptions(select, String(busy.id));
    await waitFor(() => expect(screen.getAllByRole("button", { name: /^[0-9a-f]{7}/ })).toHaveLength(4));
    expect(select).toHaveValue(String(busy.id));
    expect(ids()).toContain(busy.id);
  });

  // 버그: ?doc= 의 자료가 가지 화면의 나무 자료에 없으면(구슬 곁가지 아래) 가장 최근 변경을 고르지 못했다
  it("?doc= 의 자료가 이 화면에 그려지지 않아도 그 자료의 가장 최근 변경을 고른다", async () => {
    const { api, study, busy } = await seed();
    const head = (await api.getYggLog({ document_id: busy.id, limit: 1 })).items[0];
    renderApp(api, `/yggdrasil?category=${study.id}&doc=${busy.id}`);
    expect(await screen.findByTestId("ygg-diffpanel")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-selected-commit", head.id));
  });

  // 첫 화면(카테고리 나무)에는 자료를 그리지 않아 이 안내가 없다. 카테고리 안에서 자료가 잘릴 때 보인다
  it("explains a cut tree: the N with the most changes, and that a category shows the rest", async () => {
    const { api, study } = await seed();
    const real = api.getYggTree.bind(api);
    api.getYggTree = async (q) => ({ ...(await real(q)), total_documents: 1250, shown_documents: 200 });
    await open(api, `/yggdrasil?category=${study.id}`);
    const note = screen.getByTestId("ygg-partial");
    expect(note).toHaveTextContent("자료 1250개 중 변경이 많은 200개를 그렸습니다. 카테고리를 고르면 그 안의 자료를 볼 수 있습니다");
    expect(en.yggdrasil.partial).toContain("{{shown}}");
    expect(en.yggdrasil.partial).toMatch(/most changes/);
  });
});

describe("나무에 한 번에 그리는 자료 수", () => {
  it("화면은 자료를 80개까지만 청한다: 200개를 한 화면에 그리면 가지가 빽빽해 읽을 수 없다(소유자 지적 12-01)", async () => {
    const { TREE_MAX_DOCUMENTS, treeQuery } = await import("../../src/yggdrasil/core/treeQuery");
    expect(TREE_MAX_DOCUMENTS).toBe(80);
    expect(treeQuery()).toEqual({ max_documents: 80 });
  });
});

