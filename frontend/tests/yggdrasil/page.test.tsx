import "./slow";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ko from "../../src/locales/ko/common.json";
import { FakeApi } from "../../src/shared/api/fake";
import { layoutTree } from "../../src/yggdrasil/core/layout";
import { treeQuery } from "../../src/yggdrasil/core/treeQuery";
import { fitView, toScreen } from "../../src/yggdrasil/core/view";
import { makeFake, renderApp } from "../helpers";

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };

function stubCanvas() {
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
}

function motion(reduce: boolean) {
  window.matchMedia = ((q: string) => ({ matches: reduce && q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as unknown as typeof window.matchMedia;
}

async function seed() {
  const api = makeFake();
  const mkt = api.addCategory({ name: "Marketing" });
  const sci = api.addCategory({ name: "Science" });
  const a = api.seedDocument({ title: "Brand plan", category_id: mkt.id, body_markdown: "one\ntwo\nthree\nfour", keywords: ["brand"] });
  const b = api.seedDocument({ title: "Galaxy notes", category_id: sci.id, body_markdown: "alpha\nbeta" });
  await api.updateDocument(a.id, { row_version: a.row_version, title: "Brand plan v2", body_markdown: "one\nTWO\nthree\nfour" });
  api.seedChangeSet("analyze", [b.id], (d) => void (d.summary = "AI wrote this"));
  return { api, a, b, mkt, sci };
}

async function open(api: FakeApi, path = "/yggdrasil") {
  renderApp(api, path);
  await screen.findByTestId("ygg-page");
  // 첫 화면은 카테고리 나무(ygg-overview), 카테고리를 고르면 변경 마디 나무(ygg-canvas)
  await screen.findByTestId(path.includes("category=") ? "ygg-canvas" : "ygg-overview");
  await screen.findAllByRole("button", { name: /^[0-9a-f]{7}/ });
}

/** jsdom 의 PointerEvent 는 좌표를 받지 않을 수 있어, 좌표가 있는 마우스 이벤트에 포인터 이름을 붙여 보낸다 */
function pointer(el: Element, type: "pointerdown" | "pointermove" | "pointerup", x: number, y: number) {
  fireEvent(el, new MouseEvent(type, { clientX: x, clientY: y, bubbles: true, cancelable: true }));
}

async function nodePos(api: FakeApi, commitId: string, categoryId: number) {
  const l = layoutTree(await api.getYggTree(treeQuery(categoryId)));
  const v = fitView(l.bounds, 800, 600);
  for (const b of l.branches) for (const n of b.nodes) if (n.commit.id === commitId) return toScreen(v, n);
  throw new Error("node not found");
}

beforeEach(() => {
  try {
    localStorage.clear();
  } catch {
    /* ignore */
  }
  motion(false);
  stubCanvas();
});
afterEach(() => vi.restoreAllMocks());

describe("Yggdrasil Diff page", () => {
  it("is in the sidebar and the command palette under the exact name, and lazy loads the page", async () => {
    const { api } = await seed();
    renderApp(api, "/");
    const nav = await screen.findByRole("navigation", { name: ko.nav.label });
    const link = within(nav).getByRole("link", { name: "Yggdrasil Diff" });
    expect(link).toHaveAttribute("href", "/yggdrasil");
    expect(ko.nav.yggdrasil).toBe("Yggdrasil Diff");
    await userEvent.click(link);
    expect(await screen.findByRole("heading", { level: 1, name: "Yggdrasil Diff" })).toBeInTheDocument();
  });

  it("first view: the category tree without commit nodes or the node legend, and the storage card", async () => {
    const { api } = await seed();
    await open(api);
    expect(screen.queryByTestId("ygg-canvas")).toBeNull();
    expect(screen.queryByRole("list", { name: ko.yggdrasil.legend.title })).toBeNull();
    expect(screen.getByTestId("ygg-overview")).toHaveAttribute("data-orbs", "2");
    expect([...document.querySelectorAll("button[data-category]")].map((x) => x.getAttribute("aria-label")?.split(" ")[0]).sort()).toEqual(["Marketing", "Science"]);
    expect(api.calls.filter((c) => c.method === "getYggTree")).toHaveLength(1);
    expect(await screen.findByTestId("ygg-storage")).toBeInTheDocument();
  });

  it("inside a category draws one node per commit, the bough label, legend and storage card", async () => {
    const { api, mkt } = await seed();
    await open(api, `/yggdrasil?category=${mkt.id}`);
    expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-nodes", "2");
    expect(screen.getAllByTestId("ygg-bough-label").map((x) => x.textContent)).toEqual(["Marketing"]);
    const legend = screen.getByRole("list", { name: ko.yggdrasil.legend.title });
    expect(within(legend).getByText(ko.yggdrasil.legend.person)).toBeInTheDocument();
    expect(within(legend).getByText(ko.yggdrasil.legend.ai)).toBeInTheDocument();
    expect(within(legend).getByText(ko.yggdrasil.legend.restore)).toBeInTheDocument();
    const card = screen.getByTestId("ygg-storage");
    expect(within(card).getByText(ko.yggdrasil.storage.raw)).toBeInTheDocument();
    expect(within(card).getByText(ko.yggdrasil.storage.why)).toBeInTheDocument();
    expect(card.textContent).toMatch(/\d+%/);
    expect(api.calls.filter((c) => c.method === "getYggTree")).toHaveLength(1);
  });

  it("says so, and points to the category filter, when not every document is drawn", async () => {
    const { api, mkt } = await seed();
    const real = api.getYggTree.bind(api);
    api.getYggTree = async (q) => ({ ...(await real(q)), total_documents: 450, shown_documents: 200 });
    await open(api, `/yggdrasil?category=${mkt.id}`);
    const note = screen.getByTestId("ygg-partial");
    expect(note).toHaveTextContent("200");
    expect(note).toHaveTextContent("450");
    expect(note).toHaveTextContent("카테고리를 고르면");
  });

  it("lists commits like git log with short id, sentence, fields and +/- counts", async () => {
    const { api, a } = await seed();
    await open(api);
    const list = screen.getByRole("list", { name: ko.yggdrasil.log.listLabel });
    const rows = within(list).getAllByRole("button");
    expect(rows).toHaveLength(4);
    const head = (await api.getYggLog({ document_id: a.id })).items[0];
    const row = rows.find((r) => r.getAttribute("data-commit") === head.id)!;
    expect(within(row).getByText(head.id).tagName).toBe("CODE");
    expect(within(row).getByText("HEAD")).toBeInTheDocument();
    expect(row).toHaveTextContent("owner");
    expect(row).toHaveTextContent(ko.yggdrasil.field.title);
    expect(row).toHaveTextContent("+1");
    expect(row).toHaveTextContent("−1");
    expect(row.querySelector("time")).toHaveAttribute("title");
  });

  it("filters by document, category and actor kind", async () => {
    const { api, a, b } = await seed();
    await open(api);
    const list = () => screen.getByRole("list", { name: ko.yggdrasil.log.listLabel });
    await userEvent.selectOptions(screen.getByLabelText(ko.yggdrasil.log.filterActor), "ai");
    await waitFor(() => expect(within(list()).getAllByRole("button")).toHaveLength(1));
    expect(api.calls.some((c) => c.method === "getYggLog" && (c.args[0] as { actor?: string }).actor === "ai")).toBe(true);
    await userEvent.selectOptions(screen.getByLabelText(ko.yggdrasil.log.filterActor), "");
    await userEvent.selectOptions(screen.getByLabelText(ko.yggdrasil.log.filterDocument), String(a.id));
    await waitFor(() => expect(within(list()).getAllByRole("button")).toHaveLength(2));
    await userEvent.selectOptions(screen.getByLabelText(ko.yggdrasil.log.filterDocument), "");
    await userEvent.selectOptions(screen.getByLabelText(ko.yggdrasil.log.filterCategory), "3");
    await waitFor(() => expect(within(list()).getAllByRole("button")).toHaveLength(2));
    expect(within(list()).getAllByRole("button").every((r) => r.textContent?.includes(b.title))).toBe(true);
  });

  it("pages with next_cursor", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "Busy", body_markdown: "x" });
    for (let i = 0; i < 59; i++) await api.updateDocument(d.id, { row_version: (await api.getDocument(d.id)).row_version, body_markdown: `x${i}` });
    await open(api);
    const list = () => screen.getByRole("list", { name: ko.yggdrasil.log.listLabel });
    const count = () => list().querySelectorAll("button[data-row]").length; // 역할 조회는 느려서 직접 센다
    expect(count()).toBe(50);
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.log.more }));
    await waitFor(() => expect(count()).toBe(60));
    expect(screen.queryByRole("button", { name: ko.yggdrasil.log.more })).not.toBeInTheDocument();
  });

  it("works from the keyboard: arrows move between rows, Enter selects", async () => {
    const { api } = await seed();
    await open(api);
    const rows = within(screen.getByRole("list", { name: ko.yggdrasil.log.listLabel })).getAllByRole("button");
    rows[0].focus();
    await userEvent.keyboard("{ArrowDown}");
    expect(rows[1]).toHaveFocus();
    await userEvent.keyboard("{End}");
    expect(rows[rows.length - 1]).toHaveFocus();
    await userEvent.keyboard("{Home}{Enter}");
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByTestId("ygg-diffpanel")).toBeInTheDocument();
  });

  it("shares the selection both ways between the tree and the log", async () => {
    const { api, a, mkt } = await seed();
    await open(api, `/yggdrasil?category=${mkt.id}`);
    const canvas = screen.getByTestId("ygg-canvas");
    const first = (await api.getYggLog({ document_id: a.id })).items[1]; // created
    const p = await nodePos(api, first.id, mkt.id);
    pointer(canvas, "pointerdown", p.x, p.y);
    pointer(canvas, "pointerup", p.x, p.y);
    expect(await screen.findByTestId("ygg-diffpanel")).toHaveTextContent(first.id);
    expect(canvas).toHaveAttribute("data-selected-commit", first.id);
    expect(canvas).toHaveAttribute("data-selected-doc", String(a.id));
    const row = screen.getByRole("button", { name: new RegExp(first.id) });
    expect(row).toHaveAttribute("aria-pressed", "true");

    // 목록 -> 나무
    const head = (await api.getYggLog({ document_id: a.id })).items[0];
    await userEvent.click(screen.getByRole("button", { name: new RegExp(head.id) }));
    await waitFor(() => expect(canvas).toHaveAttribute("data-selected-commit", head.id));
  });

  it("shows the document title on hover over a branch and the commit summary over a node", async () => {
    const { api, a, mkt } = await seed();
    await open(api, `/yggdrasil?category=${mkt.id}`);
    const canvas = screen.getByTestId("ygg-canvas");
    const item = (await api.getYggLog({ document_id: a.id })).items[0];
    const p = await nodePos(api, item.id, mkt.id);
    pointer(canvas, "pointermove", p.x, p.y);
    const tip = await screen.findByTestId("ygg-tooltip");
    expect(tip).toHaveTextContent("Brand plan v2");
    expect(tip).toHaveTextContent("owner");
    fireEvent.pointerLeave(canvas);
    await waitFor(() => expect(screen.queryByTestId("ygg-tooltip")).not.toBeInTheDocument());
  });

  it("reset button and zoom buttons exist and work", async () => {
    const { api, mkt } = await seed();
    await open(api, `/yggdrasil?category=${mkt.id}`);
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.tree.zoomIn }));
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.tree.zoomOut }));
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.tree.reset }));
    expect(screen.getByTestId("ygg-canvas")).toBeInTheDocument();
  });

  it("opens a deep link: ?doc=&commit= selects both, ?doc= alone selects its HEAD", async () => {
    const { api, a, mkt } = await seed();
    const items = (await api.getYggLog({ document_id: a.id })).items;
    renderApp(api, `/yggdrasil?category=${mkt.id}&doc=${a.id}&commit=${items[1].id}`);
    expect(await screen.findByTestId("ygg-diffpanel")).toHaveTextContent(items[1].id);
    expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-selected-doc", String(a.id));
  });

  it("selects the HEAD for ?doc= without a commit", async () => {
    const { api, a } = await seed();
    const head = (await api.getYggLog({ document_id: a.id })).items[0];
    renderApp(api, `/yggdrasil?doc=${a.id}`);
    await waitFor(() => expect(screen.getByTestId("ygg-diffpanel")).toHaveTextContent(head.id));
    expect(screen.getByTestId("ygg-diffpanel")).toHaveTextContent("HEAD");
  });

  it("stops the flowing light under prefers-reduced-motion", async () => {
    const { api, mkt } = await seed();
    motion(true);
    const raf = vi.spyOn(window, "requestAnimationFrame");
    await open(api, `/yggdrasil?category=${mkt.id}`);
    expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-motion", "off");
    await new Promise((r) => setTimeout(r, 150));
    const still = raf.mock.calls.length;
    await new Promise((r) => setTimeout(r, 150));
    expect(raf.mock.calls.length).toBe(still); // 더 이상 프레임을 요청하지 않는다
  });

  it("keeps animating when motion is allowed", async () => {
    const { api, mkt } = await seed();
    motion(false);
    const raf = vi.spyOn(window, "requestAnimationFrame");
    await open(api, `/yggdrasil?category=${mkt.id}`);
    expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-motion", "on");
    const n = raf.mock.calls.length;
    await act(async () => {
      await new Promise((r) => setTimeout(r, 200));
    });
    expect(raf.mock.calls.length).toBeGreaterThan(n + 2);
  });

  it("?demo=200 draws generated data (about 3000 nodes) without calling the server API", async () => {
    const api = makeFake();
    renderApp(api, "/yggdrasil?demo=200");
    const badge = await screen.findByTestId("ygg-demo");
    expect(await screen.findByTestId("ygg-overview")).toHaveAttribute("data-orbs", "8"); // 첫 화면은 카테고리 나무
    await waitFor(() => expect(badge.textContent).toMatch(/변경 (2[5-9]|[3-9]\d)\d{2}개/)); // 약 3,000 개(2,500 넘게)를 받아 두었다
    expect(badge).toHaveTextContent("200");
    expect(api.calls.filter((c) => c.method.startsWith("getYgg"))).toEqual([]);
  });
});
