import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { formatExact } from "../src/lib/format";
import { makeFake, renderApp } from "./helpers";

function at(minutes: number): string {
  return new Date(Date.UTC(2026, 10, 30, 12, minutes, 0)).toISOString();
}

function seed() {
  const api = makeFake();
  const doc = api.seedDocument({ title: "브랜드 사례" });
  const gone = api.seedDocument({ title: "지운 자료" });
  api.audit = [];
  const target = (d: { id: number; title: string }) => ({ type: "document", id: d.id, title: d.title });
  api.logAudit("document.created", target(doc), { kind: "user", login_id: "kim" }, at(1));
  api.logAudit("document.analyzed", target(doc), { kind: "ai", login_id: "owner", on_behalf_of: "owner" }, at(2));
  api.logAudit("account.requested", { type: "account", id: 7, title: "park" }, { kind: "system" }, at(3));
  api.logAudit("document.deleted", target(gone), { kind: "user", login_id: "kim" }, at(4));
  api.logAudit("document.purged", target(gone), { kind: "system" }, at(5));
  return { api, doc, gone };
}

const rows = () => within(screen.getByRole("list", { name: ko.audit.listLabel })).getAllByRole("listitem");

describe("history page", () => {
  it("lists newest first and translates each action code", async () => {
    renderApp(seed().api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });
    expect(rows().map((r) => r.getAttribute("data-action"))).toEqual([
      "document.purged",
      "document.deleted",
      "account.requested",
      "document.analyzed",
      "document.created",
    ]);
    expect(rows()[4]).toHaveTextContent(ko.audit.actions.document_created);
    expect(rows()[3]).toHaveTextContent(ko.audit.actions.document_analyzed);
    expect(rows()[2]).toHaveTextContent(ko.audit.actions.account_requested);
  });

  it("marks user, AI and system actors differently and names who asked the AI", async () => {
    renderApp(seed().api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });
    const [purged, , requested, analyzed, created] = rows();
    const actor = (row: HTMLElement) => row.querySelector("[data-actor]") as HTMLElement;
    expect(actor(created).dataset.actor).toBe("user");
    expect(actor(created)).toHaveTextContent("kim");
    expect(actor(analyzed).dataset.actor).toBe("ai");
    expect(actor(analyzed)).toHaveTextContent(ko.audit.actorKind.ai);
    expect(actor(analyzed)).toHaveTextContent(ko.audit.onBehalf.replace("{{id}}", "owner"));
    expect(actor(requested).dataset.actor).toBe("system");
    expect(actor(requested)).toHaveTextContent(ko.audit.actorKind.system);
    expect(actor(purged).dataset.actor).toBe("system");
  });

  it("shows the exact time on hover and links to documents that still exist", async () => {
    const { api, doc } = seed();
    renderApp(api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });
    const created = rows()[4];
    expect(created.querySelector("time")).toHaveAttribute("title", formatExact(at(1), "ko"));
    expect(created.querySelector("time")).toHaveAttribute("datetime", at(1));
    expect(within(created).getByRole("link", { name: "브랜드 사례" })).toHaveAttribute("href", `/documents/${doc.id}`);
    // 휴지통으로 갔거나 완전히 지워진 자료는 링크 없이 제목만
    expect(within(rows()[0]).queryByRole("link")).not.toBeInTheDocument();
    expect(rows()[0]).toHaveTextContent("지운 자료");
    expect(within(rows()[1]).queryByRole("link")).not.toBeInTheDocument();
  });

  it("filters by actor kind, by action and by document", async () => {
    const { api, doc } = seed();
    renderApp(api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });

    await userEvent.selectOptions(screen.getByLabelText(ko.audit.filterActor), "ai");
    await waitFor(() => expect(rows()).toHaveLength(1));
    expect(rows()[0].dataset.action).toBe("document.analyzed");
    expect(api.calls.some((c) => c.method === "listAudit" && (c.args[0] as { actor?: string }).actor === "ai")).toBe(true);

    await userEvent.selectOptions(screen.getByLabelText(ko.audit.filterActor), "");
    await userEvent.selectOptions(screen.getByLabelText(ko.audit.filterAction), "document.deleted");
    await waitFor(() => expect(rows()).toHaveLength(1));
    expect(rows()[0].dataset.action).toBe("document.deleted");

    await userEvent.selectOptions(screen.getByLabelText(ko.audit.filterAction), "");
    await userEvent.type(screen.getByLabelText(ko.audit.filterDocument), String(doc.id));
    await waitFor(() => expect(rows()).toHaveLength(2));
    expect(rows().every((r) => within(r).queryByText("브랜드 사례"))).toBe(true);
  });

  it("shows an empty state with a way to clear the filters", async () => {
    renderApp(seed().api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });
    await userEvent.type(screen.getByLabelText(ko.audit.filterDocument), "999");
    expect(await screen.findByText(ko.audit.empty)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: ko.audit.clearFilters }));
    await waitFor(() => expect(rows()).toHaveLength(5));
  });

  it("pages with 'more' using next_cursor until the end", async () => {
    const api = makeFake();
    api.audit = [];
    const doc = api.seedDocument({ title: "많은 기록" });
    for (let i = 0; i < 25; i++) api.logAudit("document.updated", { type: "document", id: doc.id, title: doc.title }, { kind: "user", login_id: "kim" }, at(i));
    renderApp(api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });
    expect(rows()).toHaveLength(20);
    await userEvent.click(screen.getByRole("button", { name: ko.audit.more }));
    await waitFor(() => expect(rows()).toHaveLength(25));
    expect(new Set(rows().map((r) => r.querySelector("time")!.getAttribute("datetime"))).size).toBe(25);
    expect(screen.queryByRole("button", { name: ko.audit.more })).not.toBeInTheDocument();
  });

  it("has no edit or delete controls anywhere on the page", async () => {
    renderApp(seed().api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });
    const main = screen.getByRole("main");
    expect(within(main).queryAllByRole("button")).toEqual([]);
    for (const name of [ko.common.edit, ko.common.delete, ko.doc.delete, ko.trash.purge]) {
      expect(within(main).queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("records what the fake itself did while the app was used (upload, delete, restore)", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "기록될 자료" });
    await api.deleteDocument(d.id);
    await api.restoreTrash(d.id);
    renderApp(api, "/history");
    await screen.findByRole("list", { name: ko.audit.listLabel });
    expect(rows().map((r) => r.dataset.action)).toEqual(["document.restored", "document.deleted"]);
  });
});
