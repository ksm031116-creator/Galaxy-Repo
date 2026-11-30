import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";
import type { FakeApi } from "../src/shared/api/fake";

async function trashed(api: FakeApi, title: string, daysAgo = 0) {
  const d = api.seedDocument({ title });
  await api.deleteDocument(d.id);
  if (daysAgo) {
    const purge = new Date(Date.now() + (30 - daysAgo) * 86_400_000).toISOString();
    api.purgeAt.set(d.id, purge);
  }
  return d;
}

const memberSession = { mode: "accounts" as const, setup_required: false, user: { id: 2, login_id: "kim", role: "member" } };

describe("trash page", () => {
  it("lists deleted documents with the days left until they are purged", async () => {
    const api = makeFake();
    await trashed(api, "지난주 자료", 7);
    await trashed(api, "오늘 지운 자료");
    api.seedDocument({ title: "멀쩡한 자료" });
    renderApp(api, "/trash");
    const list = await screen.findByRole("list", { name: ko.trash.listLabel });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(within(list).getByText("지난주 자료").closest("li")).toHaveTextContent(ko.trash.daysLeft.replace("{{count}}", "23"));
    expect(within(list).getByText("오늘 지운 자료").closest("li")).toHaveTextContent(ko.trash.daysLeft.replace("{{count}}", "30"));
    expect(within(list).queryByText("멀쩡한 자료")).not.toBeInTheDocument();
  });

  it("says the last day when the purge date is today", async () => {
    const api = makeFake();
    const d = await trashed(api, "마지막 날");
    api.purgeAt.set(d.id, new Date(Date.now() - 1000).toISOString());
    renderApp(api, "/trash");
    expect(await screen.findByText(ko.trash.lastDay)).toBeInTheDocument();
  });

  it("shows an empty state", async () => {
    renderApp(makeFake(), "/trash");
    expect(await screen.findByText(ko.trash.emptyTitle)).toBeInTheDocument();
  });

  it("restores a document and the toast links to it", async () => {
    const api = makeFake();
    const d = await trashed(api, "되살릴 자료");
    renderApp(api, "/trash");
    await userEvent.click(await screen.findByRole("button", { name: `${ko.trash.restore}: 되살릴 자료` }));
    const link = await screen.findByRole("link", { name: ko.trash.open });
    expect(link).toHaveAttribute("href", `/documents/${d.id}`);
    expect(await screen.findByText(ko.trash.emptyTitle)).toBeInTheDocument();
    expect(api.documents.find((x) => x.id === d.id)?.deleted_at).toBeNull();
    await userEvent.click(link);
    expect((await screen.findAllByRole("heading", { level: 1, name: "되살릴 자료" })).length).toBeGreaterThan(0);
    expect(screen.getByRole("complementary", { name: ko.doc.info })).toBeInTheDocument();
  });

  it("shows the owner a permanent-delete button that asks for confirmation first", async () => {
    const api = makeFake();
    const d = await trashed(api, "영영 지울 자료");
    renderApp(api, "/trash");
    await userEvent.click(await screen.findByRole("button", { name: `${ko.trash.purge}: 영영 지울 자료` }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(ko.trash.purgeBody.replace("{{title}}", "영영 지울 자료"));
    expect(within(dialog).getByRole("button", { name: ko.common.cancel })).toHaveFocus();
    await userEvent.click(within(dialog).getByRole("button", { name: ko.common.cancel }));
    expect(api.documents.some((x) => x.id === d.id)).toBe(true);

    await userEvent.click(screen.getByRole("button", { name: `${ko.trash.purge}: 영영 지울 자료` }));
    await userEvent.click(await screen.findByRole("button", { name: ko.trash.purgeConfirm }));
    await waitFor(() => expect(api.documents.some((x) => x.id === d.id)).toBe(false));
    expect(await screen.findByText(ko.trash.emptyTitle)).toBeInTheDocument();
  });

  it("does not offer permanent delete to a member, but restore still works", async () => {
    const api = makeFake({ session: memberSession });
    api.addAccount({ login_id: "kim" });
    await trashed(api, "팀원이 본 자료");
    renderApp(api, "/trash");
    await screen.findByRole("button", { name: `${ko.trash.restore}: 팀원이 본 자료` });
    expect(screen.queryByRole("button", { name: new RegExp(`^${ko.trash.purge}`) })).not.toBeInTheDocument();
  });

  it("reports a failed restore with the error message", async () => {
    const { ApiError } = await import("../src/shared/api/client");
    const api = makeFake();
    await trashed(api, "실패할 자료");
    api.failNext = { method: "restoreTrash", error: new ApiError(404, "document.not_found") };
    renderApp(api, "/trash");
    await userEvent.click(await screen.findByRole("button", { name: `${ko.trash.restore}: 실패할 자료` }));
    expect(await screen.findByText(ko.errors.document.not_found)).toBeInTheDocument();
  });
});

describe("undo after deleting a document", () => {
  it("offers an undo action in the toast that restores the document", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "잘못 지운 자료" });
    renderApp(api, `/documents/${d.id}`);
    await userEvent.click(await screen.findByRole("button", { name: ko.doc.delete }));
    await userEvent.click(await screen.findByRole("button", { name: ko.doc.deleteConfirm }));
    await waitFor(() => expect(api.documents[0].deleted_at).not.toBeNull());
    await userEvent.click(await screen.findByRole("button", { name: ko.trash.undo }));
    await waitFor(() => expect(api.documents[0].deleted_at).toBeNull());
    const links = await screen.findAllByRole("link", { name: ko.trash.open });
    expect(links[0]).toHaveAttribute("href", `/documents/${d.id}`);
    expect(api.calls.filter((c) => c.method === "restoreTrash")).toHaveLength(1);
  });
});
