import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

function seed() {
  const api = makeFake();
  const mkt = api.addCategory({ name: "마케팅" });
  const brand = api.addCategory({ name: "브랜드", parent_id: mkt.id });
  const cases = api.addCategory({ name: "사례", parent_id: brand.id, is_new: true });
  const sci = api.addCategory({ name: "자연과학" });
  api.seedDocument({ title: "마케팅 개론", category_id: mkt.id });
  api.seedDocument({ title: "브랜드 전략", category_id: brand.id });
  api.seedDocument({ title: "리뉴얼 사례", category_id: cases.id, category_reason: "사례를 다뤄 분류" });
  api.seedDocument({ title: "은하 이야기", category_id: sci.id });
  return { api, mkt, brand, cases, sci };
}

const tree = () => screen.findByRole("tree", { name: ko.catpage.treeLabel });
const item = (name: string) => screen.getByRole("treeitem", { name: new RegExp(`^${name}`) });

describe("categories page", () => {
  it("shows the tree with own and total counts, the new badge and the uncategorized node", async () => {
    const { api } = seed();
    api.seedDocument({ title: "분류 전", category_id: 1 });
    renderApp(api, "/categories");
    const t = await tree();
    const mkt = within(t).getByRole("treeitem", { name: /마케팅/ });
    expect(mkt).toHaveTextContent(ko.catpage.count.replace("{{count}}", "1"));
    expect(mkt).toHaveTextContent(ko.catpage.total.replace("{{count}}", "3"));
    expect(mkt).toHaveAttribute("aria-level", "1");
    expect(mkt).toHaveAttribute("aria-expanded", "false");
    // 하위는 접혀 있다
    expect(within(t).queryByRole("treeitem", { name: /브랜드/ })).not.toBeInTheDocument();
    // 미분류도 보이고 맨 뒤에 있다
    const items = within(t).getAllByRole("treeitem");
    expect(items[items.length - 1]).toHaveTextContent(ko.common.uncategorized);
  });

  it("expands with the chevron, up to four levels, and shows the new badge", async () => {
    const { api, cases } = seed();
    api.addCategory({ name: "해외", parent_id: cases.id });
    renderApp(api, "/categories");
    await tree();
    for (const id of [2, 3, 4]) {
      await userEvent.click(screen.getByTestId(`toggle-${id}`));
    }
    const t = screen.getByRole("tree");
    expect(within(t).getByRole("treeitem", { name: /해외/ })).toHaveAttribute("aria-level", "4");
    expect(within(t).getByRole("treeitem", { name: /사례/ })).toHaveTextContent(ko.catpage.newBadge);
  });

  it("selecting a node lists its documents and shows the breadcrumb path", async () => {
    const { api } = seed();
    renderApp(api, "/categories");
    await tree();
    await userEvent.click(screen.getByTestId("toggle-2"));
    await userEvent.click(screen.getByTestId("toggle-3"));
    await userEvent.click(item("사례"));
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent("마케팅 > 브랜드 > 사례");
    const list = await screen.findByRole("list", { name: ko.catpage.docsOf.replace("{{name}}", "사례") });
    expect(within(list).getByText("리뉴얼 사례")).toBeInTheDocument();
    expect(within(list).queryByText("마케팅 개론")).not.toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "listDocuments" && JSON.stringify(c.args[0]).includes('"category_id":4'))).toBe(true);
  });

  it("opens with the selected node and its ancestors expanded when the address has ?selected=", async () => {
    const { api, cases } = seed();
    renderApp(api, `/categories?selected=${cases.id}`);
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent("마케팅 > 브랜드 > 사례");
    expect(await within(screen.getByRole("tree")).findByRole("treeitem", { name: /사례/ })).toHaveAttribute("aria-selected", "true");
  });

  it("lists only the documents directly in a node, and asks for include_descendants when the toggle is on", async () => {
    const { api, sci } = seed();
    const astro = api.addCategory({ name: "천문학", parent_id: sci.id });
    api.seedDocument({ title: "별의 일생", category_id: astro.id });
    renderApp(api, `/categories?selected=${sci.id}`);
    expect(await screen.findByText("은하 이야기")).toBeInTheDocument();
    expect(screen.queryByText("별의 일생")).not.toBeInTheDocument();
    const toggle = screen.getByRole("checkbox", { name: ko.catpage.includeDescendants.replace("{{count}}", "2") });
    expect(toggle).not.toBeChecked();
    await userEvent.click(toggle);
    expect(await screen.findByText("별의 일생")).toBeInTheDocument();
    expect(screen.getByText("은하 이야기")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "listDocuments" && (c.args[0] as { include_descendants?: boolean }).include_descendants === true)).toBe(true);
  });

  it("works with the keyboard: arrows move, right expands, left collapses, Enter selects", async () => {
    const { api } = seed();
    renderApp(api, "/categories");
    await tree();
    const first = item("마케팅");
    first.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(first).toHaveAttribute("aria-expanded", "true");
    await userEvent.keyboard("{ArrowDown}");
    const brand = item("브랜드");
    expect(brand).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}");
    expect(item("사례")).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(brand).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(brand).toHaveAttribute("aria-expanded", "false");
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent("마케팅 > 브랜드");
    await userEvent.keyboard("{End}");
    expect(within(screen.getByRole("tree")).getAllByRole("treeitem").at(-1)).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(first).toHaveFocus();
  });

  it("only one tree item is reachable with Tab", async () => {
    const { api } = seed();
    renderApp(api, "/categories");
    const t = await tree();
    expect(within(t).getAllByRole("treeitem").filter((i) => i.tabIndex === 0)).toHaveLength(1);
  });

  it("shows an empty state when there are no categories", async () => {
    const api = makeFake();
    api.categories = [];
    renderApp(api, "/categories");
    expect(await screen.findByText(ko.catpage.noCategories)).toBeInTheDocument();
  });
});

describe("category path is shown the same way everywhere", () => {
  it("home list, search results and the document view show the full path", async () => {
    const { api, cases } = seed();
    const doc = api.documents.find((d) => d.category?.id === cases.id)!;
    const path = "마케팅 > 브랜드 > 사례";

    const home = renderApp(api, "/");
    const row = (await screen.findByRole("link", { name: "리뉴얼 사례" })).closest("li")!;
    expect(within(row).getByTestId("category-path")).toHaveTextContent(path);
    home.unmount();

    const search = renderApp(api, "/search?q=리뉴얼");
    const card = (await screen.findByRole("link", { name: "리뉴얼 사례" })).closest("li")!;
    expect(within(card).getByTestId("category-path")).toHaveTextContent(path);
    search.unmount();

    renderApp(api, `/documents/${doc.id}`);
    const nav = await screen.findByRole("navigation", { name: ko.doc.category });
    expect(nav).toHaveTextContent("마케팅>브랜드>사례");
    expect(within(nav).getByRole("link", { name: "브랜드" })).toHaveAttribute("href", `/categories?selected=${doc.category!.path[1].id}`);
    expect(screen.getByText("사례를 다뤄 분류")).toBeInTheDocument();
  });
});
