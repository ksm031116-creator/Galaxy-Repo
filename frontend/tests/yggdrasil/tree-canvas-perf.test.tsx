// 확대 화면(TreeCanvas)의 이름표 자리 계산(placeBoughLabels)은 무겁다(곁가지 12개·마디 1,000개에서 1번 24ms).
// 마우스를 움직이거나 끄는 동안에는 다시 계산하지 않고, 손을 떼거나 확대·축소가 끝나야 다시 계산한다.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ko from "../../src/locales/ko/common.json";
import { layoutTree } from "../../src/yggdrasil/core/layout";
import * as viewMod from "../../src/yggdrasil/core/view";
import { TreeCanvas } from "../../src/yggdrasil/ui/TreeCanvas";
import { tree } from "./helpers";

vi.mock("../../src/yggdrasil/core/view", async (orig) => {
  const real = await orig<typeof import("../../src/yggdrasil/core/view")>();
  return { ...real, placeBoughLabels: vi.fn(real.placeBoughLabels) };
});

const W = 900;
const H = 600;
const spy = viewMod.placeBoughLabels as unknown as ReturnType<typeof vi.fn>;

beforeEach(() => {
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ x: 0, y: 0, left: 0, top: 0, right: W, bottom: H, width: W, height: H, toJSON: () => ({}) } as DOMRect);
  spy.mockClear();
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const props = { selectedDoc: null, selectedCommit: null, onSelectCommit: () => {}, onSelectDocument: () => {}, reducedMotion: true, onEnterCategory: () => {} };
const labelPos = () => screen.getAllByTestId("ygg-bough-label").map((x) => ({ x: parseFloat((x as HTMLElement).style.left), y: parseFloat((x as HTMLElement).style.top) }));
// jsdom 에는 PointerEvent 가 없어 fireEvent.pointerMove 는 좌표를 싣지 못한다. 마우스 이벤트로 좌표를 실어 보낸다
const pointer = (el: Element, type: string, x: number, y: number) => fireEvent(el, new MouseEvent(type, { clientX: x, clientY: y, bubbles: true, cancelable: true }));
const layout = () => layoutTree(tree([{ id: 1, docs: [1, 2, 3] }, { id: 2, docs: [4, 5] }, { id: 3, docs: [6] }]));

describe("TreeCanvas: 이름표 자리 계산은 보기가 바뀔 때만", () => {
  it("마우스를 움직여도 이름표 자리를 다시 계산하지 않는다", () => {
    render(<TreeCanvas layout={layout()} {...props} />);
    const canvas = screen.getByTestId("ygg-canvas");
    const before = spy.mock.calls.length;
    expect(before).toBeGreaterThan(0);
    for (let i = 0; i < 30; i++) pointer(canvas, "pointermove", 20 + i * 25, 40 + i * 15);
    expect(spy.mock.calls.length).toBe(before);
  });

  it("끄는 동안에는 이미 놓은 자리를 옮긴 만큼만 움직이고, 손을 떼면 한 번 다시 계산한다", () => {
    render(<TreeCanvas layout={layout()} {...props} />);
    const canvas = screen.getByTestId("ygg-canvas");
    const start = labelPos();
    const before = spy.mock.calls.length;
    pointer(canvas, "pointerdown", 100, 100);
    for (let i = 1; i <= 20; i++) pointer(canvas, "pointermove", 100 + i * 3, 100 + i * 2);
    expect(spy.mock.calls.length).toBe(before);
    // 60, 40 만큼 끌었으니 이름표도 그만큼 옮겨져 있다
    labelPos().forEach((p, i) => {
      expect(p.x).toBeCloseTo(start[i].x + 60, 6);
      expect(p.y).toBeCloseTo(start[i].y + 40, 6);
    });
    pointer(canvas, "pointerup", 160, 140);
    expect(spy.mock.calls.length).toBe(before + 1);
  });

  it("휠로 확대하는 동안은 다시 계산하지 않고, 멈춘 뒤 한 번 다시 계산한다", () => {
    vi.useFakeTimers();
    render(<TreeCanvas layout={layout()} {...props} />);
    const canvas = screen.getByTestId("ygg-canvas");
    const before = spy.mock.calls.length;
    for (let i = 0; i < 10; i++) fireEvent.wheel(canvas, { deltaY: -40, clientX: 300, clientY: 300 });
    expect(spy.mock.calls.length).toBe(before);
    act(() => {
      vi.advanceTimersByTime(500);
    });
    expect(spy.mock.calls.length).toBe(before + 1);
  });

  it("확대 단추는 누를 때마다 바로 다시 계산한다", () => {
    render(<TreeCanvas layout={layout()} {...props} />);
    const before = spy.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: ko.yggdrasil.tree.zoomIn }));
    expect(spy.mock.calls.length).toBe(before + 1);
  });
});
