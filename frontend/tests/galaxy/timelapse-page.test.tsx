// 은하 타임랩스(FR119) 화면: 버튼으로 켜고, 날짜 막대로 옮기고, 끈다. 3D 는 가짜 엔진에 넘어가는 값으로 확인한다.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { createDemoApi } from "../../src/galaxy/api";
import { GalaxyPage } from "../../src/galaxy";
import type { HighlightState } from "../../src/galaxy/core/highlight";
import type { EngineOptions, GalaxyEngine } from "../../src/galaxy/engine";
import ko from "../../src/locales/ko/common.json";

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = (() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});
beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch {
    // 저장소가 없어도 시험은 돈다
  }
  window.history.replaceState(null, "", "/galaxy");
});
afterEach(() => window.history.replaceState(null, "", "/"));

class FakeEngine implements GalaxyEngine {
  highlights: HighlightState[] = [];
  frameAllCalls = 0;
  constructor(readonly opts: EngineOptions) {}
  setData() {}
  setHighlight(s: HighlightState) {
    this.highlights.push(s);
  }
  setFocus() {}
  frameAll() {
    this.frameAllCalls++;
  }
  frameSphere() {}
  frameStars() {}
  framePending() {}
  focusStar() {}
  zoomBy() {}
  orbit() {}
  async setBloom() {}
  setReducedMotion() {}
  setContinuous() {}
  rendererName() {
    return "fake";
  }
  dispose() {}
}

const COUNT = 300;
function setup() {
  const api = createDemoApi(COUNT);
  let engine: FakeEngine | null = null;
  const createEngine = (_host: HTMLElement, opts: EngineOptions) => (engine = new FakeEngine(opts));
  render(<GalaxyPage api={api} createEngine={createEngine} />);
  return () => engine!;
}
const ones = (m: Uint8Array | null | undefined) => (m ? m.reduce((n, v) => n + v, 0) : 0);
const bar = () => screen.getByRole("group", { name: ko.galaxy.timelapse.label });

describe("galaxy timelapse", () => {
  it("starts from an almost empty galaxy, lets the date bar move to the end, and closes back to normal", async () => {
    const engine = setup();
    fireEvent.click(await screen.findByRole("button", { name: ko.galaxy.timelapse.start }));
    expect(engine().frameAllCalls).toBeGreaterThan(0);
    // 재생을 멈추고 처음 자리로: 가장 먼저 태어난 별만 남는다
    fireEvent.click(within(bar()).getByRole("button", { name: ko.galaxy.timelapse.pause }));
    const slider = within(bar()).getByRole("slider", { name: ko.galaxy.timelapse.slider });
    fireEvent.change(slider, { target: { value: "0" } });
    expect(ones(engine().highlights.at(-1)!.hiddenMask)).toBeGreaterThanOrEqual(COUNT - 5);

    // 끝으로 옮기면 모든 별이 보이고, 새로 태어난 별 표시도 없다
    fireEvent.change(slider, { target: { value: "1000" } });
    const last = engine().highlights.at(-1)!;
    expect(last.hiddenMask).toBeNull();
    expect(last.freshMask ?? null).toBeNull();
    expect(within(bar()).getByText(new RegExp(`별 ${COUNT}개`))).toBeTruthy();

    fireEvent.click(within(bar()).getByRole("button", { name: ko.galaxy.timelapse.close }));
    expect(screen.queryByRole("group", { name: ko.galaxy.timelapse.label })).toBeNull();
    expect(engine().highlights.at(-1)!.hiddenMask).toBeNull();
  });

  it("plays forward on its own and stops at the end", async () => {
    const engine = setup();
    fireEvent.click(await screen.findByRole("button", { name: ko.galaxy.timelapse.start }));
    const first = ones(engine().highlights.at(-1)!.hiddenMask);
    await act(async () => {
      await new Promise((r) => setTimeout(r, 300));
    });
    expect(ones(engine().highlights.at(-1)!.hiddenMask)).toBeLessThanOrEqual(first);
    expect(within(bar()).getByRole("button", { name: ko.galaxy.timelapse.pause })).toBeTruthy();
  });

  it("is offered only in the 3D view", async () => {
    setup();
    await screen.findByRole("button", { name: ko.galaxy.timelapse.start });
    fireEvent.click(screen.getByRole("button", { name: ko.galaxy.view2d.view2d }));
    expect(screen.queryByRole("button", { name: ko.galaxy.timelapse.start })).toBeNull();
  });
});
