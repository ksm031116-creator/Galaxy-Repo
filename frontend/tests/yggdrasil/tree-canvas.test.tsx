import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ko from "../../src/locales/ko/common.json";
import { layoutTree } from "../../src/yggdrasil/core/layout";
import { fitView, placeLabels, toScreen } from "../../src/yggdrasil/core/view";
import { TreeCanvas } from "../../src/yggdrasil/ui/TreeCanvas";
import { tree } from "./helpers";

const W = 900;
const H = 600;

beforeEach(() => {
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ x: 0, y: 0, left: 0, top: 0, right: W, bottom: H, width: W, height: H, toJSON: () => ({}) } as DOMRect);
});
afterEach(() => vi.restoreAllMocks());

const props = { selectedDoc: null, selectedCommit: null, onSelectCommit: () => {}, onSelectDocument: () => {}, reducedMotion: true, onEnterCategory: () => {} };
const labelLeft = () => screen.getAllByTestId("ygg-bough-label").map((x) => parseFloat((x as HTMLElement).style.left));

describe("TreeCanvas: 가지 확대 화면", () => {
  it("다른 카테고리로 들어가 곁가지가 바뀌면, 확대해 두었어도 새 가지 전체가 보이게 처음 위치로 맞춘다", async () => {
    const a = layoutTree(tree([{ id: 1, docs: [1, 2, 3] }, { id: 2, docs: [4, 5] }]));
    const b = layoutTree(tree([{ id: 7, docs: [10, 11, 12, 13, 14, 15] }, { id: 8, docs: [16] }, { id: 9, docs: [17, 18] }]));
    const { rerender } = render(<TreeCanvas layout={a} {...props} />);
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.tree.zoomIn }));
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.tree.zoomIn }));
    rerender(<TreeCanvas layout={b} {...props} />);
    const v = fitView(b.bounds, W, H);
    const want = placeLabels(b.boughs.map((x) => toScreen(v, x.tip)), 140, 22).map((p) => p.x);
    expect(labelLeft()).toHaveLength(3);
    labelLeft().forEach((x, i) => expect(x).toBeCloseTo(want[i], 6));
  });

  it("같은 카테고리의 자료가 새로 고쳐져도 사용자가 맞춘 확대는 그대로 둔다", async () => {
    const a = layoutTree(tree([{ id: 1, docs: [1, 2, 3] }, { id: 2, docs: [4, 5] }]));
    const { rerender } = render(<TreeCanvas layout={a} {...props} />);
    await userEvent.click(screen.getByRole("button", { name: ko.yggdrasil.tree.zoomIn }));
    const zoomed = labelLeft();
    const a2 = layoutTree(tree([{ id: 1, docs: [1, 2, 3], commits: 4 }, { id: 2, docs: [4, 5] }]));
    rerender(<TreeCanvas layout={a2} {...props} />);
    const fit = placeLabels(a2.boughs.map((x) => toScreen(fitView(a2.bounds, W, H), x.tip)), 140, 22).map((p) => p.x);
    expect(labelLeft().some((x, i) => Math.abs(x - fit[i]) > 1)).toBe(true);
    expect(zoomed).toHaveLength(2);
  });
});
