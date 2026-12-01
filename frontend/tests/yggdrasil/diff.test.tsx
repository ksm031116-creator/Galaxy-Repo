import "./slow";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ko from "../../src/locales/ko/common.json";
import type { YggDiff } from "../../src/shared/api/types";
import { DiffView } from "../../src/yggdrasil/ui/DiffPanel";
import { makeFake, renderApp } from "../helpers";
import fixtures from "../fixtures/ygg/diffs.json";

const diffs = fixtures as unknown as Record<"edit" | "first" | "notComparable" | "truncated", YggDiff>;

describe("DiffView", () => {
  it("shows field changes as before -> after above the body", () => {
    render(<DiffView diff={diffs.edit} mode="unified" />);
    const fields = screen.getByRole("list", { name: ko.yggdrasil.diff.fieldsTitle });
    const summary = within(fields).getAllByRole("listitem")[0];
    expect(summary).toHaveTextContent(ko.yggdrasil.field.summary);
    expect(summary).toHaveTextContent(ko.yggdrasil.diff.empty); // 이전: 없음
    expect(summary).toHaveTextContent("A short summary");
    expect(within(fields).getAllByRole("listitem")[1]).toHaveTextContent("brand, renewal");
  });

  it("formats each field by its shape: category path, unclassified, original file, none", () => {
    render(<DiffView diff={diffs.edit} mode="unified" />);
    const item = (f: string) => document.querySelector(`[data-field="${f}"]`)!;
    expect(item("category")).toHaveTextContent("Marketing");
    expect(item("category")).toHaveTextContent("Marketing › Brand");
    expect(item("original")).toHaveTextContent(ko.yggdrasil.diff.empty);
    expect(item("original")).toHaveTextContent("brand.pdf · 1.2 MB · 0123456789ab");
  });

  it("shows an empty category as unclassified and a null original as none", () => {
    const diff = { ...diffs.edit, fields: [
      { field: "category", before: [], after: ["Law"] },
      { field: "original", before: { name: "a.pdf", size_bytes: 10, hash: "abcdef0123456789" }, after: null },
      { field: "keywords", before: [], after: ["x"] },
    ] } as YggDiff;
    render(<DiffView diff={diff} mode="unified" />);
    expect(document.querySelector('[data-field="category"]')).toHaveTextContent(ko.yggdrasil.diff.unclassified);
    expect(document.querySelector('[data-field="original"]')).toHaveTextContent("a.pdf · 10 B · abcdef012345");
    expect(document.querySelector('[data-field="original"]')).toHaveTextContent(ko.yggdrasil.diff.empty);
    expect(document.querySelector('[data-field="keywords"]')).toHaveTextContent(ko.yggdrasil.diff.empty);
  });

  it("does not crash on an unknown field or an unexpected value shape", () => {
    const diff = { ...diffs.edit, fields: [
      { field: "mystery", before: { a: 1 }, after: 42 },
      { field: "original", before: { weird: true }, after: "text" },
      { field: "category", before: "Law", after: null },
    ] } as unknown as YggDiff;
    render(<DiffView diff={diff} mode="unified" />);
    expect(screen.getByRole("list", { name: ko.yggdrasil.diff.fieldsTitle })).toBeInTheDocument();
    expect(document.querySelector('[data-field="mystery"]')).toHaveTextContent("42");
  });

  it("unified view: line numbers, + and minus markers (not only colour), collapsed regions", () => {
    render(<DiffView diff={diffs.edit} mode="unified" />);
    const table = screen.getByRole("table", { name: ko.yggdrasil.diff.tableLabel });
    expect(table).toHaveAttribute("data-mode", "unified");
    const del = table.querySelector('[data-op="-"]')!;
    expect(del).toHaveTextContent("removed line");
    expect(del.querySelector(".ygg-op")).toHaveTextContent("−");
    expect(del.querySelectorAll(".ygg-no")[0]).toHaveTextContent("11");
    const adds = table.querySelectorAll('[data-op="+"]');
    expect(adds).toHaveLength(2);
    expect(adds[0].querySelector(".ygg-op")).toHaveTextContent("+");
    expect(adds[0].querySelectorAll(".ygg-no")[1]).toHaveTextContent("11");
    // 맨 앞 9줄, 두 hunk 사이 26줄, 마지막 hunk 뒤 10줄(전체 50줄) 접힘
    const gaps = screen.getAllByTestId("ygg-gap").map((g) => g.textContent);
    expect(gaps).toEqual([9, 26, 10].map((n) => ko.yggdrasil.diff.collapsed.replace("{{count}}", String(n))));
    expect(screen.getByText(/\+2/)).toBeInTheDocument();
  });

  it("split view puts the removed and added lines side by side", () => {
    render(<DiffView diff={diffs.edit} mode="split" />);
    const table = screen.getByRole("table", { name: ko.yggdrasil.diff.tableLabel });
    expect(table).toHaveAttribute("data-mode", "split");
    const pairs = table.querySelectorAll(".ygg-pair");
    const changed = [...pairs].find((p) => p.querySelector('[data-op="-"]'))!;
    expect(changed.querySelector('[data-op="-"]')).toHaveTextContent("removed line");
    expect(changed.querySelector('[data-op="+"]')).toHaveTextContent("added line one");
    // 더한 줄이 하나 더 많으면 왼쪽은 빈 칸
    const second = [...pairs].find((p) => p.textContent?.includes("added line two"))!;
    expect(second.querySelector(".ygg-cell.empty")).not.toBeNull();
  });

  it("uses a monospace body for code documents only", () => {
    const { unmount } = render(<DiffView diff={diffs.first} mode="unified" />);
    expect(screen.getByRole("table")).toHaveClass("mono");
    unmount();
    render(<DiffView diff={diffs.edit} mode="unified" />);
    expect(screen.getByRole("table")).not.toHaveClass("mono");
  });

  it("uses a monospace body when the commit has a document language, whatever the title is", () => {
    const diff = { ...diffs.edit, to: { ...diffs.edit.to, document_language: "python" } };
    render(<DiffView diff={diff} mode="unified" />);
    expect(screen.getByRole("table")).toHaveClass("mono");
  });

  it("does not guess code from the title extension or a code fence any more", () => {
    const diff = { ...diffs.edit, to: { ...diffs.edit.to, document_title: "main.py", document_language: null } };
    render(<DiffView diff={diff} mode="unified" />);
    expect(screen.getByRole("table")).not.toHaveClass("mono");
  });

  it("first commit: everything is shown as added with a note", () => {
    render(<DiffView diff={diffs.first} mode="unified" />);
    expect(screen.getByText(ko.yggdrasil.diff.first)).toBeInTheDocument();
    expect(document.querySelectorAll('[data-op="-"]')).toHaveLength(0);
    expect(document.querySelectorAll('[data-op="+"]')).toHaveLength(3);
  });

  it("not comparable: says so and shows no table", () => {
    render(<DiffView diff={diffs.notComparable} mode="unified" />);
    expect(screen.getByTestId("ygg-not-comparable")).toHaveTextContent(ko.yggdrasil.diff.notComparable);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("truncated: tells that only the first lines are shown", () => {
    render(<DiffView diff={diffs.truncated} mode="unified" />);
    expect(screen.getByTestId("ygg-truncated")).toHaveTextContent(ko.yggdrasil.diff.truncated);
    expect(screen.getByRole("table")).toBeInTheDocument();
  });
});

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };
beforeEach(() => {
  try {
    localStorage.clear();
  } catch {
    /* ignore */
  }
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
});
afterEach(() => vi.restoreAllMocks());

async function seedEdited() {
  const api = makeFake();
  const d = api.seedDocument({ title: "Notes", body_markdown: "a\nb\nc\nd\ne\nf\ng\nh", original_name: "notes.txt", size_bytes: 40 });
  await api.updateDocument(d.id, { row_version: d.row_version, body_markdown: "a\nb\nc\nD\ne\nf\ng\nh", keywords: ["k"] });
  return { api, d, items: (await api.getYggLog({ document_id: d.id })).items };
}

describe("diff panel in the page", () => {
  it("shows the header, the field change, the line change and the actions", async () => {
    const { api, d, items } = await seedEdited();
    renderApp(api, `/yggdrasil?doc=${d.id}&commit=${items[0].id}`);
    const panel = await screen.findByTestId("ygg-diffpanel");
    await within(panel).findByTestId("ygg-diff-view");
    expect(panel).toHaveTextContent(items[0].id);
    expect(panel).toHaveTextContent("HEAD");
    expect(panel).toHaveTextContent("owner");
    expect(panel.querySelector('[data-field="keywords"]')).not.toBeNull();
    expect(panel.querySelector('[data-op="-"]')).toHaveTextContent("d");
    expect(panel.querySelector('[data-op="+"]')).toHaveTextContent("D");
    expect(within(panel).queryByRole("button", { name: ko.yggdrasil.restore.button })).not.toBeInTheDocument(); // HEAD 는 되돌릴 것이 없다
    expect(within(panel).getByRole("link", { name: ko.yggdrasil.original })).toHaveAttribute("href", `/api/documents/${d.id}/revisions/${items[0].id}/original`);
    expect(within(panel).getByRole("link", { name: ko.yggdrasil.openDocument })).toHaveAttribute("href", `/documents/${d.id}`);
  });

  it("hides the original download when there is no original, and restore on the first commit", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "Memo", kind: "memo", has_original: false, original_name: null, size_bytes: null });
    const first = (await api.getYggLog({ document_id: d.id })).items[0];
    renderApp(api, `/yggdrasil?doc=${d.id}&commit=${first.id}`);
    const panel = await screen.findByTestId("ygg-diffpanel");
    await within(panel).findByTestId("ygg-diff-view");
    expect(within(panel).queryByRole("link", { name: ko.yggdrasil.original })).not.toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: ko.yggdrasil.restore.button })).not.toBeInTheDocument();
    expect(panel).toHaveTextContent(ko.yggdrasil.diff.first);
  });

  it("remembers the unified/split choice", async () => {
    const { api, d, items } = await seedEdited();
    const first = renderApp(api, `/yggdrasil?doc=${d.id}&commit=${items[0].id}`);
    await screen.findByRole("table");
    expect(screen.getByRole("table")).toHaveAttribute("data-mode", "unified");
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.diff.split }));
    expect(screen.getByRole("table")).toHaveAttribute("data-mode", "split");
    first.unmount();
    renderApp(api, `/yggdrasil?doc=${d.id}&commit=${items[0].id}`);
    await waitFor(() => expect(screen.getByRole("table")).toHaveAttribute("data-mode", "split"));
    expect(screen.getByRole("button", { name: ko.yggdrasil.diff.split })).toHaveAttribute("aria-pressed", "true");
  });

  it("restore: uses restore_version_no (the state right after that change), shows the 7-letter commit id, then refreshes", async () => {
    const { api, d, items } = await seedEdited();
    const older = items[1]; // created: 직후 모습 = 버전 1
    expect(older.restore_version_no).toBe(1);
    renderApp(api, `/yggdrasil?category=1&doc=${d.id}&commit=${older.id}`); // 마디 나무는 카테고리 안에서만 보인다
    const panel = await screen.findByTestId("ygg-diffpanel");
    await within(panel).findByTestId("ygg-diff-view");
    const treeCalls = api.calls.filter((c) => c.method === "getYggTree").length;
    await userEvent.click(within(panel).getByRole("button", { name: ko.yggdrasil.restore.button }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(ko.yggdrasil.restore.title.replace("{{id}}", older.id));
    expect(api.calls.some((c) => c.method === "restoreVersion")).toBe(false); // 확인 전에는 하지 않는다
    await userEvent.click(within(dialog).getByRole("button", { name: ko.yggdrasil.restore.confirm }));
    await waitFor(() => expect(api.calls.some((c) => c.method === "restoreVersion" && c.args[0] === d.id && c.args[1] === older.restore_version_no)).toBe(true));
    const newest = (await api.getYggLog({ document_id: d.id })).items[0];
    expect(newest.action).toBe("restored");
    await waitFor(() => expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-selected-commit", newest.id));
    expect(api.calls.filter((c) => c.method === "getYggTree").length).toBeGreaterThan(treeCalls);
    await waitFor(() => expect(screen.getByRole("button", { name: new RegExp(newest.id) })).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-nodes", "3");
  });

  it("restore button is hidden on the HEAD commit (restore_version_no is null)", async () => {
    const { api, d, items } = await seedEdited();
    expect(items[0].restore_version_no).toBeNull();
    renderApp(api, `/yggdrasil?doc=${d.id}&commit=${items[0].id}`);
    const panel = await screen.findByTestId("ygg-diffpanel");
    await within(panel).findByTestId("ygg-diff-view");
    expect(within(panel).queryByRole("button", { name: ko.yggdrasil.restore.button })).not.toBeInTheDocument();
  });

  it("restore cancel does nothing", async () => {
    const { api, d, items } = await seedEdited();
    renderApp(api, `/yggdrasil?doc=${d.id}&commit=${items[1].id}`);
    const panel = await screen.findByTestId("ygg-diffpanel");
    await within(panel).findByTestId("ygg-diff-view");
    await userEvent.click(within(panel).getByRole("button", { name: ko.yggdrasil.restore.button }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: ko.common.cancel }));
    expect(api.calls.some((c) => c.method === "restoreVersion")).toBe(false);
  });

  it("shows the error message when the commit does not exist", async () => {
    const { api, d } = await seedEdited();
    renderApp(api, `/yggdrasil?doc=${d.id}&commit=nope000`);
    expect(await screen.findByRole("alert")).toHaveTextContent(ko.errors.commit.not_found);
  });
});
