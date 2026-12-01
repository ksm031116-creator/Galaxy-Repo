import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import en from "../src/locales/en/common.json";
import { ApiError } from "../src/shared/api/client";
import { ERROR_CODES, errorKey } from "../src/shared/api/errors";
import { makeFake, renderApp } from "./helpers";

const memberSession = { mode: "accounts" as const, setup_required: false, user: { id: 2, login_id: "kim", role: "member" } };
const deleteButton = () => screen.queryByRole("button", { name: ko.catpage.delete });

function seed(options = {}) {
  const api = makeFake(options);
  const mkt = api.addCategory({ name: "마케팅" });
  const brand = api.addCategory({ name: "브랜딩 사례", parent_id: mkt.id });
  const sci = api.addCategory({ name: "자연과학" });
  return { api, mkt, brand, sci };
}

describe("delete a category (screen)", () => {
  it("shows the button only when the category and everything below hold no documents", async () => {
    const { api, mkt, sci } = seed();
    api.seedDocument({ title: "별 이야기", category_id: sci.id });
    const view = renderApp(api, `/categories?selected=${mkt.id}`);
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent("마케팅");
    expect(deleteButton()).toBeInTheDocument();
    view.unmount();
    renderApp(api, `/categories?selected=${sci.id}`);
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent("자연과학");
    expect(deleteButton()).not.toBeInTheDocument();
  });

  it("hides the button when a document sits in a category below", async () => {
    const { api, mkt, brand } = seed();
    api.seedDocument({ title: "리뉴얼", category_id: brand.id });
    renderApp(api, `/categories?selected=${mkt.id}`);
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent("마케팅");
    expect(deleteButton()).not.toBeInTheDocument();
  });

  it("never offers it for the uncategorized node", async () => {
    const { api } = seed();
    renderApp(api, "/categories?selected=1");
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent(ko.common.uncategorized);
    expect(deleteButton()).not.toBeInTheDocument();
  });

  it("is hidden from team members", async () => {
    const { api, mkt } = seed({ session: memberSession });
    renderApp(api, `/categories?selected=${mkt.id}`);
    expect(await screen.findByTestId("breadcrumb")).toHaveTextContent("마케팅");
    expect(deleteButton()).not.toBeInTheDocument();
  });

  it("asks first with the number of categories below, then deletes, refreshes the list and says it is done", async () => {
    const { api, mkt } = seed();
    renderApp(api, `/categories?selected=${mkt.id}`);
    await screen.findByTestId("breadcrumb");
    await userEvent.click(deleteButton()!);
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(ko.catpage.deleteBody.replace("{{name}}", "마케팅").replace("{{count}}", "1"));
    expect(api.calls.some((c) => c.method === "deleteCategory")).toBe(false);
    const listCalls = api.calls.filter((c) => c.method === "listCategories").length;
    await userEvent.click(within(dialog).getByRole("button", { name: ko.catpage.deleteConfirm }));
    await waitFor(() => expect(api.calls.filter((c) => c.method === "deleteCategory")).toEqual([{ method: "deleteCategory", args: [mkt.id] }]));
    expect(await screen.findByText(ko.catpage.deleted)).toBeInTheDocument();
    await waitFor(() => expect(api.calls.filter((c) => c.method === "listCategories").length).toBeGreaterThan(listCalls));
    const tree = await screen.findByRole("tree", { name: ko.catpage.treeLabel });
    expect(within(tree).queryByRole("treeitem", { name: /마케팅/ })).not.toBeInTheDocument();
    expect(within(tree).getByRole("treeitem", { name: /자연과학/ })).toBeInTheDocument();
    expect(await screen.findByText(ko.catpage.selectPrompt)).toBeInTheDocument();
  });

  it("does nothing when the question is cancelled", async () => {
    const { api, mkt } = seed();
    renderApp(api, `/categories?selected=${mkt.id}`);
    await screen.findByTestId("breadcrumb");
    await userEvent.click(deleteButton()!);
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: ko.common.cancel }));
    expect(api.calls.some((c) => c.method === "deleteCategory")).toBe(false);
    expect(screen.getByTestId("breadcrumb")).toHaveTextContent("마케팅");
  });

  it.each(["category.not_empty", "category.protected", "category.not_found"])("turns the server code %s into a sentence", async (code) => {
    const { api, mkt } = seed();
    renderApp(api, `/categories?selected=${mkt.id}`);
    await screen.findByTestId("breadcrumb");
    api.failNext = { method: "deleteCategory", error: new ApiError(409, code) };
    await userEvent.click(deleteButton()!);
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: ko.catpage.deleteConfirm }));
    const sentence = ko.errors.category[code.split(".")[1] as "not_found"];
    expect(await screen.findByText(sentence)).toBeInTheDocument();
  });
});

describe("delete a category (fake API follows the same rules as the server)", () => {
  it("deletes the whole branch", async () => {
    const { api, mkt } = seed();
    await api.deleteCategory(mkt.id);
    expect(api.categories.map((c) => c.name)).toEqual(["미분류", "자연과학"]);
  });

  it("409 not_empty when a live document is below, but trashed documents do not count", async () => {
    const { api, mkt, brand } = seed();
    const d = api.seedDocument({ title: "리뉴얼", category_id: brand.id });
    await expect(api.deleteCategory(mkt.id)).rejects.toMatchObject({ status: 409, code: "category.not_empty" });
    await api.deleteDocument(d.id);
    await api.deleteCategory(mkt.id);
    expect(api.categories.some((c) => c.id === mkt.id)).toBe(false);
  });

  it("409 protected for the uncategorized node, 404 for unknown or already deleted, 403 for members", async () => {
    const { api, mkt } = seed();
    await expect(api.deleteCategory(1)).rejects.toMatchObject({ status: 409, code: "category.protected" });
    await expect(api.deleteCategory(999)).rejects.toMatchObject({ status: 404, code: "category.not_found" });
    await api.deleteCategory(mkt.id);
    await expect(api.deleteCategory(mkt.id)).rejects.toMatchObject({ status: 404, code: "category.not_found" });
    const member = seed({ session: memberSession });
    await expect(member.api.deleteCategory(member.sci.id)).rejects.toMatchObject({ status: 403, code: "auth.forbidden" });
  });
});

describe("delete a category (words)", () => {
  it("knows the three new codes in both languages", () => {
    for (const code of ["category.not_empty", "category.protected", "category.not_found"]) {
      expect(ERROR_CODES).toContain(code);
      expect(errorKey(code)).toBe(`errors.${code}`);
    }
    for (const lang of [ko, en]) {
      expect(lang.errors.category.not_empty).toBeTruthy();
      expect(lang.errors.category.protected).toBeTruthy();
      expect(lang.catpage.delete && lang.catpage.deleteBody && lang.catpage.deleted && lang.audit.actions.category_deleted).toBeTruthy();
    }
  });
});
