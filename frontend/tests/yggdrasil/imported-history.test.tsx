import "./slow";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import en from "../../src/locales/en/common.json";
import ko from "../../src/locales/ko/common.json";
import { layoutTree } from "../../src/yggdrasil/core/layout";
import { treeQuery } from "../../src/yggdrasil/core/treeQuery";
import { fitView, toScreen } from "../../src/yggdrasil/core/view";
import type { FakeApi } from "../../src/shared/api/fake";
import { makeFake, renderApp } from "../helpers";

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };
const NOTE = "lab/dock_control_node_0815_fix.py";

beforeEach(() => {
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
  try {
    localStorage.clear();
  } catch {
    /* ignore */
  }
});
afterEach(() => vi.restoreAllMocks());

/** 문서 하나에 변경 둘: 첫 변경은 그대로, 두 번째 변경에 가져온 이력(메모와 원래 시각)을 붙인다 */
async function seed() {
  const api = makeFake();
  const a = api.seedDocument({ title: "Dock control", body_markdown: "one\ntwo" });
  await api.updateDocument(a.id, { row_version: a.row_version, body_markdown: "one\nTWO" });
  const list = api.commitLog.get(a.id)!;
  list[1].commit.note = NOTE;
  list[1].commit.recorded_at = "2026-12-01T05:03:00.000Z";
  list[1].commit.at = "2026-08-15T10:10:00.000Z";
  return { api, a, marked: list[1].commit.id, plain: list[0].commit.id };
}

async function open(api: FakeApi) {
  renderApp(api, "/yggdrasil?category=1"); // 변경 마디는 카테고리(여기서는 미분류) 안에서만 보인다
  await screen.findByTestId("ygg-canvas");
  await screen.findAllByRole("button", { name: /^[0-9a-f]{7}/ });
}

describe("imported history on Yggdrasil Diff", () => {
  it("shows the note under the sentence in the log row (title has the full text) and marks imported rows with text", async () => {
    const { api, marked, plain } = await seed();
    await open(api);
    const row = screen.getByRole("button", { name: new RegExp(marked) });
    const note = within(row).getByTestId("ygg-log-note");
    expect(note).toHaveTextContent(NOTE);
    expect(note).toHaveAttribute("title", NOTE);
    expect(note.className).toMatch(/truncate/);
    expect(note.className).toMatch(/font-mono/);
    expect(within(row).getByText(ko.yggdrasil.history.badge)).toBeInTheDocument();
    const other = screen.getByRole("button", { name: new RegExp(plain) });
    expect(within(other).queryByTestId("ygg-log-note")).not.toBeInTheDocument();
    expect(within(other).queryByText(ko.yggdrasil.history.badge)).not.toBeInTheDocument();
  });

  it("shows the note and the real recorded time in the diff header", async () => {
    const { api, marked, plain } = await seed();
    await open(api);
    await userEvent.click(screen.getByRole("button", { name: new RegExp(marked) }));
    const panel = await screen.findByTestId("ygg-diffpanel");
    expect(await within(panel).findByTestId("ygg-diff-note")).toHaveTextContent(NOTE);
    const recorded = within(panel).getByTestId("ygg-diff-recorded");
    expect(recorded).toHaveTextContent("가져온 이력 · 넣은 때");
    expect(recorded).toHaveTextContent("2026");
    await userEvent.click(screen.getByRole("button", { name: new RegExp(plain) }));
    await waitFor(() => expect(screen.queryByTestId("ygg-diff-note")).not.toBeInTheDocument());
    expect(screen.queryByTestId("ygg-diff-recorded")).not.toBeInTheDocument();
  });

  it("adds the note to the tree hover text", async () => {
    const { api, marked } = await seed();
    await open(api);
    const l = layoutTree(await api.getYggTree(treeQuery(1)));
    const v = fitView(l.bounds, 800, 600);
    const node = l.branches.flatMap((b) => b.nodes).find((n) => n.commit.id === marked)!;
    const p = toScreen(v, node);
    fireEvent(screen.getByTestId("ygg-canvas"), new MouseEvent("pointermove", { clientX: p.x, clientY: p.y, bubbles: true, cancelable: true }));
    expect(await screen.findByTestId("ygg-tooltip")).toHaveTextContent(NOTE);
  });

  it("has Korean and English wording only in the locale files", () => {
    expect(ko.yggdrasil.history.recorded).toContain("{{time}}");
    expect(en.yggdrasil.history.recorded).toContain("{{time}}");
    expect(ko.yggdrasil.history.badge).not.toBe(en.yggdrasil.history.badge);
  });
});
