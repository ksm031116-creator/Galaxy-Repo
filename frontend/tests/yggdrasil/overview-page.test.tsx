// 첫 화면(카테고리를 고르지 않았을 때)은 카테고리 나무 한 그루. 가지를 누르면 확대되며 그 카테고리의 변경 이력 나무로 바뀐다.
import "./slow";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppProviders } from "../../src/app/App";
import en from "../../src/locales/en/common.json";
import ko from "../../src/locales/ko/common.json";
import { httpApi } from "../../src/shared/api/http";
import type { FakeApi } from "../../src/shared/api/fake";
import { createDemoMethods } from "../../src/yggdrasil/core/demo";
import { YggdrasilPage } from "../../src/yggdrasil/YggdrasilPage";
import { makeFake } from "../helpers";

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };

function motion(reduce: boolean) {
  window.matchMedia = ((q: string) => ({ matches: reduce && q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as unknown as typeof window.matchMedia;
}

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch {
    // 저장소가 없어도 시험은 돈다
  }
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
  motion(false);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

/** 숲 › (참나무, 소나무 › 솔방울), 바다(아래 없음), 빈 칸(자료 없음) */
async function seed() {
  const api = makeFake();
  const forest = api.addCategory({ name: "숲" });
  const oak = api.addCategory({ name: "참나무", parent_id: forest.id });
  const pine = api.addCategory({ name: "소나무", parent_id: forest.id });
  const cone = api.addCategory({ name: "솔방울", parent_id: pine.id });
  const sea = api.addCategory({ name: "바다" });
  const empty = api.addCategory({ name: "빈 칸" });
  const a = api.seedDocument({ title: "Acorn", category_id: oak.id, body_markdown: "a" });
  await api.updateDocument(a.id, { row_version: a.row_version, body_markdown: "a2" });
  api.seedDocument({ title: "Cone", category_id: cone.id, body_markdown: "b" });
  api.seedDocument({ title: "Wave", category_id: sea.id, body_markdown: "c" });
  const gone = api.seedDocument({ title: "Gone", category_id: sea.id, body_markdown: "d" });
  await api.deleteDocument(gone.id);
  return { api, forest, oak, pine, cone, sea, empty };
}

function renderPage(api: FakeApi | typeof httpApi, path = "/yggdrasil") {
  const Probe = () => <output data-testid="loc">{useLocation().search}</output>;
  const router = createMemoryRouter([{ path: "/yggdrasil", element: <><YggdrasilPage /><Probe /></> }], { initialEntries: [path] });
  render(<AppProviders api={api as FakeApi}><RouterProvider router={router} /></AppProviders>);
}

const enterName = (name: string, n: number) => ko.yggdrasil.overview.enter.replace("{{name}}", name).replace("{{commits}}", n.toLocaleString("en-US"));

describe("Yggdrasil overview API", () => {
  it("fake: sums documents and commits including sub-categories, without the trash", async () => {
    const { api, forest, oak, pine, cone, sea, empty } = await seed();
    const o = await api.getYggOverview();
    const by = (id: number) => o.categories.find((c) => c.id === id)!;
    expect(by(forest.id)).toMatchObject({ parent_id: null, name: "숲", documents: 2, commits: 3 });
    expect(by(oak.id)).toMatchObject({ parent_id: forest.id, documents: 1, commits: 2 });
    expect(by(pine.id)).toMatchObject({ documents: 1, commits: 1 });
    expect(by(cone.id)).toMatchObject({ parent_id: pine.id, documents: 1, commits: 1 });
    expect(by(sea.id)).toMatchObject({ documents: 1, commits: 1 });
    expect(by(empty.id)).toMatchObject({ documents: 0, commits: 0 });
    expect(typeof by(forest.id).color_index).toBe("number");
    expect(o.generated_at).toMatch(/^\d{4}-/);
  });

  it("http: GET /api/yggdrasil/overview", async () => {
    const fn = vi.fn(async () => Response.json({ generated_at: "2026-12-01T00:00:00Z", categories: [] }));
    vi.stubGlobal("fetch", fn);
    await httpApi.getYggOverview();
    expect((fn.mock.calls[0] as unknown as [string])[0]).toBe("/api/yggdrasil/overview");
  });

  it("demo (?demo=N) answers the overview without the server", async () => {
    const demo = createDemoMethods(60);
    const o = await demo.getYggOverview();
    const tree = await demo.getYggTree();
    expect(o.categories.filter((c) => c.parent_id === null).map((c) => c.id)).toEqual(tree.branches.map((b) => b.category.id));
    expect(o.categories.every((c) => c.documents > 0 && c.commits >= c.documents)).toBe(true);
  });
});

describe("Yggdrasil first view: one tree of categories", () => {
  it("shows the category tree with a real button per category, and no commit nodes", async () => {
    const { api, forest, oak, pine, sea } = await seed();
    renderPage(api);
    const canvas = await screen.findByTestId("ygg-overview");
    expect(canvas).toHaveAttribute("role", "img");
    expect(screen.queryByTestId("ygg-canvas")).toBeNull(); // 변경 마디를 그리는 나무는 없다
    await screen.findByRole("button", { name: enterName("숲", 3) });
    for (const [name, n] of [["참나무", 2], ["소나무", 1], ["바다", 1]] as const) expect(screen.getByRole("button", { name: enterName(name, n) })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /빈 칸/ })).toBeNull(); // 자료가 없는 카테고리는 그리지 않는다
    expect(screen.queryByRole("button", { name: /솔방울/ })).toBeNull(); // 손자는 구슬 둘레의 작은 가지일 뿐
    expect(canvas).toHaveAttribute("data-orbs", "3"); // 참나무, 소나무, 바다(아래가 없어 스스로 구슬)
    // 첫 화면에서는 마디 범례와 "일부만 보임"을 숨기고 한 줄 안내를 둔다
    expect(screen.queryByRole("list", { name: ko.yggdrasil.legend.title })).toBeNull();
    expect(screen.queryByTestId("ygg-partial")).toBeNull();
    expect(screen.getByText(ko.yggdrasil.overview.hint)).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "getYggOverview")).toBe(true);
    void [forest, oak, pine, sea];
  });

  it("clicking a branch zooms in briefly, then enters the category: address, tree and log follow", async () => {
    const { api, pine } = await seed();
    renderPage(api);
    await userEvent.click(await screen.findByRole("button", { name: enterName("소나무", 1) }));
    expect(screen.getByTestId("ygg-overview")).toHaveAttribute("data-zooming", "true");
    expect(screen.getByTestId("loc").textContent).not.toContain("category="); // 아직 움직이는 중
    await waitFor(() => expect(screen.getByTestId("loc").textContent).toContain(`category=${pine.id}`));
    expect(await screen.findByTestId("ygg-canvas")).toBeInTheDocument(); // 확대 화면(TreeCanvas)
    expect(screen.queryByTestId("ygg-overview")).toBeNull();
    expect(screen.getByLabelText(ko.yggdrasil.log.filterCategory)).toHaveValue(String(pine.id));
    expect(screen.getByRole("list", { name: ko.yggdrasil.legend.title })).toBeInTheDocument();
  });

  it("switches at once under prefers-reduced-motion", async () => {
    const { api, forest } = await seed();
    motion(true);
    renderPage(api);
    await userEvent.click(await screen.findByRole("button", { name: enterName("숲", 3) }));
    expect(screen.getByTestId("loc").textContent).toContain(`category=${forest.id}`);
    expect(await screen.findByTestId("ygg-canvas")).toBeInTheDocument();
  });

  it("the trail's 'all' goes back to the first view", async () => {
    const { api, sea } = await seed();
    renderPage(api, `/yggdrasil?category=${sea.id}`);
    await screen.findByTestId("ygg-canvas");
    const trail = screen.getByRole("navigation", { name: ko.categoryTrail.label });
    await userEvent.click(within(trail).getByRole("button", { name: ko.categoryTrail.all }));
    expect(await screen.findByTestId("ygg-overview")).toBeInTheDocument();
    expect(screen.queryByTestId("ygg-canvas")).toBeNull();
    expect(screen.getByTestId("loc").textContent).not.toContain("category=");
  });

  it("shows the empty sentence when there is nothing yet", async () => {
    renderPage(makeFake());
    expect(await screen.findByText(ko.yggdrasil.tree.empty)).toBeInTheDocument();
  });

  it("does not wait for the commit tree to draw the first view", async () => {
    const { api } = await seed();
    api.getYggTree = () => new Promise(() => {}); // 끝나지 않는 나무 자료
    renderPage(api);
    expect(await screen.findByRole("button", { name: enterName("숲", 3) })).toBeInTheDocument();
  });

  it("has the wording in both languages", () => {
    for (const lang of [ko, en]) {
      expect(lang.yggdrasil.overview.enter).toContain("{{name}}");
      expect(lang.yggdrasil.overview.enter).toContain("{{commits}}");
      expect(lang.yggdrasil.overview.hint).toBeTruthy();
      expect(lang.yggdrasil.overview.label).toBeTruthy();
    }
  });
});
