// 첫 화면 캔버스(OverviewCanvas)의 동작: 창 크기를 끄는 동안 배치를 매번 처음부터 다시 하지 않는다 등
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ko from "../../src/locales/ko/common.json";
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

describe("OverviewCanvas: 확대 움직임", () => {
  it("움직이는 도중 첫 화면 자료가 새로 와도 움직임을 처음부터 다시 하지 않는다", () => {
    vi.useFakeTimers();
    try {
      const onEnter = vi.fn();
      const { rerender } = render(<OverviewCanvas categories={cats} onEnterCategory={onEnter} reducedMotion={false} />);
      fireEvent.click(screen.getAllByRole("button")[0]);
      expect(screen.getByTestId("ygg-overview")).toHaveAttribute("data-zooming", "true");
      act(() => {
        vi.advanceTimersByTime(300);
      });
      // 새로 고쳐진 자료(같은 내용의 새 배열, 커밋 수만 늘어남)
      rerender(<OverviewCanvas categories={cats.map((c) => ({ ...c, commits: c.commits + 1 }))} onEnterCategory={onEnter} reducedMotion={false} />);
      act(() => {
        vi.advanceTimersByTime(200);
      });
      expect(onEnter).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("첫 화면: 부모가 목록에 없는 카테고리", () => {
  it("부모가 목록에 없으면(지워진 부모) 맨 위 카테고리로 그린다", () => {
    const orphan: YggOverviewCategory[] = [
      { id: 5, parent_id: 99, name: "고아", color_index: 1, documents: 2, commits: 4 },
      { id: 6, parent_id: 5, name: "아이", color_index: 1, documents: 1, commits: 2 },
    ];
    const L = ovMod.layoutOverview(orphan, { width: 900, height: 600 });
    expect(L.tops.map((t) => t.id)).toEqual([5]);
    expect(L.orbs.map((o) => o.id)).toEqual([6]);
  });

  it("그래도 그릴 맨 위 카테고리가 없으면 빈 캔버스 대신 비어 있음 문구를 보인다", () => {
    // 서로를 부모로 가리키는 잘못된 목록
    const loop: YggOverviewCategory[] = [
      { id: 7, parent_id: 8, name: "가", color_index: 1, documents: 1, commits: 1 },
      { id: 8, parent_id: 7, name: "나", color_index: 2, documents: 1, commits: 1 },
    ];
    render(<OverviewCanvas categories={loop} onEnterCategory={() => {}} reducedMotion />);
    expect(screen.getByText(ko.yggdrasil.tree.empty)).toBeInTheDocument();
  });
});
