// 가지 화면이 배치(layoutBranch)를 몇 번 돌리는가: 칸 크기를 알기 전에는 돌리지 않고, 한 번 그릴 때 많아야 세 번
// (기본 1 + 굵기·이름표 보정 많아야 2), 창 크기를 끄는 동안에는 배율만 맞추고 멈춘 뒤 한 번만 다시 배치한다.
import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { branchScene, sceneQuery } from "../../src/yggdrasil/core/branchScene";
import { createDemoMethods } from "../../src/yggdrasil/core/demo";
import * as layoutMod from "../../src/yggdrasil/core/layout";
import { TreeCanvas } from "../../src/yggdrasil/ui/TreeCanvas";

vi.mock("../../src/yggdrasil/core/layout", async (orig) => {
  const real = await orig<typeof import("../../src/yggdrasil/core/layout")>();
  return { ...real, layoutBranch: vi.fn(real.layoutBranch) };
});
const calls = () => (layoutMod.layoutBranch as unknown as ReturnType<typeof vi.fn>).mock.calls.length;

const rect = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };
let observed: (() => void) | null = null;

beforeEach(() => {
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockImplementation(() => ({ ...rect }) as DOMRect);
  globalThis.ResizeObserver = class {
    constructor(cb: () => void) {
      observed = cb;
    }
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  (layoutMod.layoutBranch as unknown as ReturnType<typeof vi.fn>).mockClear();
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  rect.width = 800;
  rect.height = 600;
});

async function setup() {
  const demo = createDemoMethods(120, { tops: 1, boughs: 11, levels: 2, commits: [1, 30] });
  const scene = branchScene((await demo.getYggOverview()).categories, 1)!;
  const tree = await demo.getYggTree(sceneQuery(scene)!);
  const props = { scene, tree, selectedDoc: null, selectedCommit: null, onSelectCommit: () => {}, onSelectDocument: () => {}, reducedMotion: true, onEnterCategory: () => {}, tint: [120, 200, 160] as [number, number, number] };
  return props;
}

describe("숨은 이름표의 버튼", () => {
  // 버그: 마지막 단계 곁가지는 구슬이 없어 이름표가 숨어도 버튼이 이름표 크기 그대로 숨은 자리에 남고, DOM 에서 뒤에 와
  // 보이는 다른 이름표를 덮었다(보이는 A 를 눌렀는데 숨은 B 로 들어감)
  it.each([[360, 300], [480, 360], [800, 600]])("칸 %i×%i: 보이는 이름표 버튼 위에 다른 버튼이 놓이지 않는다", async (w, h) => {
    rect.width = w;
    rect.height = h;
    const props = await setup();
    render(<TreeCanvas {...props} />);
    const all = Array.from(document.querySelectorAll<HTMLButtonElement>("[data-testid=ygg-bough]"));
    const box = (b: HTMLButtonElement) => ({ x: parseFloat(b.style.left), y: parseFloat(b.style.top), w: parseFloat(b.style.width), h: parseFloat(b.style.height) });
    const hit = (a: ReturnType<typeof box>, b: ReturnType<typeof box>) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
    const hidden = all.filter((b) => b.dataset.hidden === "true");
    if (w === 360) expect(hidden.length).toBeGreaterThan(0);
    // 숨은 버튼은 24px
    for (const b of hidden) expect([box(b).w, box(b).h]).toEqual([24, 24]);
    all.forEach((b, i) => {
      if (b.dataset.hidden === "true") return;
      // 보이는 버튼과 겹치는 숨은 버튼은 모두 DOM 에서 앞(아래)에 있다
      all.forEach((o, j) => {
        if (o !== b && o.dataset.hidden === "true" && hit(box(b), box(o))) expect(j, `${o.title} 가 ${b.title} 위`).toBeLessThan(i);
      });
    });
    // 숨은 마지막 단계 곁가지(구슬 없음)의 버튼은 보이는 버튼과 아예 겹치지 않는다
    const leafIds = new Set(props.scene.kids.filter((k) => k.grand.length === 0).map((k) => String(k.id)));
    for (const o of hidden.filter((x) => leafIds.has(x.dataset.category!)))
      for (const b of all.filter((x) => x.dataset.hidden !== "true")) expect(hit(box(b), box(o)), `${o.title} x ${b.title}`).toBe(false);
  });
});

describe("가지 화면의 배치 횟수", () => {
  it("칸 크기를 알기 전에는 배치하지 않고, 한 번 그릴 때 많아야 세 번", async () => {
    const props = await setup();
    rect.width = 0;
    rect.height = 0;
    const r = render(<TreeCanvas {...props} />);
    expect(calls()).toBe(0);
    rect.width = 800;
    rect.height = 600;
    act(() => observed!());
    expect(calls()).toBeGreaterThan(0);
    expect(calls()).toBeLessThanOrEqual(3);
    // 같은 칸에서 다시 그려도(선택이 바뀌어도) 배치는 다시 돌지 않는다
    const before = calls();
    r.rerender(<TreeCanvas {...props} selectedDoc={1} />);
    expect(calls()).toBe(before);
  });

  it("크기가 연속으로 10번 바뀌면, 그동안은 배치하지 않고 멈춘 뒤 한 번만 다시 배치한다", async () => {
    const props = await setup();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    render(<TreeCanvas {...props} />);
    const first = calls();
    expect(first).toBeLessThanOrEqual(3);
    for (let i = 1; i <= 10; i++) {
      rect.width = 800 + i * 40;
      rect.height = 600 + i * 25;
      act(() => observed!());
      act(() => vi.advanceTimersByTime(50));
    }
    expect(calls()).toBe(first);
    act(() => vi.advanceTimersByTime(200));
    const relayout = calls() - first;
    // 재배치 한 번(칸 크기와 무관한 기본 배치는 다시 돌지 않으므로 보정 1~2번)
    expect(relayout).toBeGreaterThan(0);
    expect(relayout).toBeLessThanOrEqual(2);
  });
});
