import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { compareWithCurrent } from "../src/features/versions/compare";
import { ApiError } from "../src/shared/api/client";
import { makeFake, renderApp } from "./helpers";

async function edited() {
  const api = makeFake();
  const doc = api.seedDocument({ title: "원본 제목", keywords: ["가"] });
  await api.updateDocument(doc.id, { row_version: doc.row_version, title: "새 제목", keywords: ["가", "나"] });
  return { api, doc };
}

describe("compareWithCurrent", () => {
  it("marks only the fields whose text differs", async () => {
    const { api, doc } = await edited();
    const snap = (await api.getVersion(doc.id, 1)).snapshot;
    const rows = compareWithCurrent(snap, await api.getDocument(doc.id));
    const changed = rows.filter((r) => r.changed).map((r) => r.field);
    expect(changed).toEqual(["title", "keywords"]);
    expect(rows.find((r) => r.field === "title")).toMatchObject({ before: "원본 제목", now: "새 제목" });
    expect(rows.find((r) => r.field === "category")?.changed).toBe(false);
  });
});

describe("version panel", () => {
  const open = async (api: ReturnType<typeof makeFake>, id: number) => {
    renderApp(api, `/documents/${id}`);
    await userEvent.click(await screen.findByRole("tab", { name: ko.versions.tab }));
  };

  it("lists versions with who, when and which fields, newest first", async () => {
    const { api, doc } = await edited();
    api.seedChangeSet("analyze", [doc.id], (d) => {
      d.summary = "AI 요약";
    });
    await open(api, doc.id);
    const list = await screen.findByRole("list", { name: ko.versions.title });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveAttribute("data-version", "3");
    expect(rows[0]).toHaveTextContent(ko.versions.byAi);
    expect(rows[0]).toHaveTextContent(ko.versions.field.summary);
    expect(rows[1]).toHaveTextContent("owner");
    expect(rows[1]).toHaveTextContent(ko.versions.field.title);
    expect(rows[1]).toHaveTextContent(ko.versions.field.keywords);
  });

  it("compares a version with the current state side by side and marks changed fields", async () => {
    const { api, doc } = await edited();
    await open(api, doc.id);
    await userEvent.click(await screen.findByRole("button", { name: ko.versions.compareWith.replace("{{n}}", "1") }));
    const cmp = await screen.findByTestId("version-compare");
    expect(cmp.querySelector('[data-field="title"]')).toHaveAttribute("data-changed", "true");
    expect(cmp.querySelector('[data-field="title"]')).toHaveTextContent("원본 제목");
    expect(cmp.querySelector('[data-field="title"]')).toHaveTextContent("새 제목");
    expect(cmp.querySelector('[data-field="body"]')).toHaveAttribute("data-changed", "false");
  });

  it("restores after a confirmation and the document shows the old content again", async () => {
    const { api, doc } = await edited();
    await open(api, doc.id);
    await userEvent.click(await screen.findByRole("button", { name: ko.versions.restoreFrom.replace("{{n}}", "1") }));
    expect(api.documents.find((d) => d.id === doc.id)?.title).toBe("새 제목");
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: ko.versions.restoreConfirm }));
    await waitFor(() => expect(api.documents.find((d) => d.id === doc.id)?.title).toBe("원본 제목"));
    expect(await screen.findByRole("heading", { level: 1, name: "원본 제목" })).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "restoreVersion" && c.args[1] === 1)).toBe(true);
    // 되돌린 것도 새 버전으로 남는다
    expect(await screen.findAllByRole("listitem", {}, { timeout: 4000 })).toBeTruthy();
    await waitFor(() => expect(api.versionLog.get(doc.id)).toHaveLength(3));
  });

  it("cancelling the confirmation changes nothing", async () => {
    const { api, doc } = await edited();
    await open(api, doc.id);
    await userEvent.click(await screen.findByRole("button", { name: ko.versions.restoreFrom.replace("{{n}}", "1") }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: ko.common.cancel }));
    expect(api.calls.some((c) => c.method === "restoreVersion")).toBe(false);
  });
});

describe("AI change sets page", () => {
  function seeded() {
    const api = makeFake();
    const a = api.seedDocument({ title: "가" });
    const b = api.seedDocument({ title: "나" });
    api.seedChangeSet("analyze", [a.id, b.id], (d) => {
      d.summary = "AI가 바꿈";
    }, { summary: "자료 2건 정리" });
    return { api, a };
  }

  it("is in the navigation and linked from the change log", async () => {
    const { api } = seeded();
    renderApp(api, "/history");
    expect(await screen.findByRole("link", { name: ko.nav.changes })).toHaveAttribute("href", "/changes");
    expect(screen.getByRole("link", { name: ko.audit.toChanges })).toHaveAttribute("href", "/changes");
  });

  it("shows what a set did and how many items, and reverts it after confirming", async () => {
    const { api, a } = seeded();
    renderApp(api, "/changes");
    const row = await screen.findByText("자료 2건 정리");
    const li = row.closest("li")!;
    expect(li).toHaveTextContent(ko.changes.items.replace("{{count}}", "2"));
    expect(li).toHaveTextContent(ko.changes.kind.analyze);
    await userEvent.click(within(li).getByRole("button", { name: /되돌리기/ }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: ko.changes.revert }));
    await waitFor(() => expect(li).toHaveAttribute("data-reverted", "true"));
    expect(api.documents.find((d) => d.id === a.id)?.summary).toBe("가 요약");
  });

  it("handles 409 change_set.already_reverted with its own message and refreshes the list", async () => {
    const { api } = seeded();
    renderApp(api, "/changes");
    const li = (await screen.findByText("자료 2건 정리")).closest("li")!;
    // 다른 화면에서 먼저 되돌린 것처럼 만든다
    api.failNext = { method: "revertChangeSet", error: new ApiError(409, "change_set.already_reverted") };
    api.changeSets[0].reverted_at = new Date().toISOString();
    await userEvent.click(within(li).getByRole("button", { name: /되돌리기/ }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: ko.changes.revert }));
    expect(await screen.findByText(ko.errors.change_set.already_reverted)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("자료 2건 정리").closest("li")).toHaveAttribute("data-reverted", "true"));
  });

  it("shows an empty state", async () => {
    renderApp(makeFake(), "/changes");
    expect(await screen.findByText(ko.changes.empty)).toBeInTheDocument();
  });
});
