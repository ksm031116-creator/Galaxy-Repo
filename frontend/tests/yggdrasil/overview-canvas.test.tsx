// 첫 화면 캔버스(OverviewCanvas)의 동작: 창 크기를 끄는 동안 배치를 매번 처음부터 다시 하지 않는다 등
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { YggOverviewCategory } from "../../src/shared/api/types";
import * as ovMod from "../../src/yggdrasil/core/overviewTree";
import { OverviewCanvas } from "../../src/yggdrasil/ui/OverviewCanvas";

vi.mock("../../src/yggdrasil/core/overviewTree", async (orig) => {
  const real = await orig<typeof import("../../src/yggdrasil/core/overviewTree")>();
  return { ...real, layoutOverview: vi.fn(real.layoutOverview) };
});
const layoutSpy = ovMod.layoutOverview as unknown as ReturnType<typeof vi.fn>;

let box = { w: 1400, h: 600 };
let observers: Array<() => void> = [];
class RO {
  cb: () => void;
  constructor(cb: () => void) {
    this.cb = cb;
  }
  observe() {
    observers.push(this.cb);
  }
  unobserve() {}
  disconnect() {
    observers = observers.filter((c) => c !== this.cb);
  }
}

beforeEach(() => {
  box = { w: 1400, h: 600 };
  observers = [];
  vi.stubGlobal("ResizeObserver", RO);
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" || p === "createLinearGradient" ? () => ({ addColorStop() {} }) : p === "measureText" ? () => ({ width: 40 }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(() => ({ x: 0, y: 0, left: 0, top: 0, right: box.w, bottom: box.h, width: box.w, height: box.h, toJSON: () => ({}) }) as DOMRect);
  layoutSpy.mockClear();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const cats: YggOverviewCategory[] = [
  { id: 1, parent_id: null, name: "숲", color_index: 1, documents: 3, commits: 5 },
  { id: 2, parent_id: 1, name: "참나무", color_index: 1, documents: 2, commits: 3 },
  { id: 3, parent_id: null, name: "바다", color_index: 2, documents: 1, commits: 1 },
];

const resizeTo = (w: number, h: number) =>
  act(() => {
    box = { w, h };
    observers.forEach((cb) => cb());
  });

describe("OverviewCanvas: 창 크기를 끄는 동안", () => {
  it("계산 좌표의 폭이 같으면 배치를 다시 하지 않는다", () => {
    render(<OverviewCanvas categories={cats} onEnterCategory={() => {}} reducedMotion />);
    const settled = layoutSpy.mock.calls.length;
    // 넓은 칸은 모두 같은 계산 폭(최대 폭)이 된다
    for (let w = 1401; w < 1440; w += 3) resizeTo(w, 600);
    expect(layoutSpy.mock.calls.length).toBe(settled);
    // 좁은 칸에서도 몇 px 바뀌는 것은 같은 단위로 묶인다
    resizeTo(800, 600);
    const at800 = layoutSpy.mock.calls.length;
    resizeTo(801, 600);
    resizeTo(802, 600);
    expect(layoutSpy.mock.calls.length).toBe(at800);
    // 많이 바뀌면 다시 계산한다
    resizeTo(1000, 600);
    expect(layoutSpy.mock.calls.length).toBeGreaterThan(at800);
    expect(screen.getByTestId("ygg-overview")).toHaveAttribute("data-tops", "2");
  });
});
