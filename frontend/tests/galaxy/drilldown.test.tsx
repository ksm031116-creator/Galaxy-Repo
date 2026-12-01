// 전체 구조에서 카테고리를 눌러 확대해 들어가기(FR118): 주소·뒤로 가기·Esc, 범례, 길 표시, 바깥 별 흐리게,
// 2D 원 눌러 확대, 목록 보기 거르기. 3D 는 가짜 엔진을 끼워 엔진에 넘어가는 값으로 확인한다.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import type { GalaxyApi } from "../../src/galaxy/api";
import { createDemoApi } from "../../src/galaxy/api";
import { GalaxyPage } from "../../src/galaxy";
import { DIM_OUTSIDE_FOCUS, type HighlightState } from "../../src/galaxy/core/highlight";
import type { LabelScope } from "../../src/galaxy/core/labels";
import type { Galaxy, GalaxyLabel, Vec3 } from "../../src/galaxy/core/types";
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
  spheres: Array<{ center: Vec3; radius: number }> = [];
  frameAllCalls = 0;
  scopes: Array<LabelScope | null> = [];
  colors: Array<Float32Array | null> = [];
  constructor(readonly opts: EngineOptions) {}
  setData() {}
  setHighlight(s: HighlightState) {
    this.highlights.push(s);
  }
  setFocus(scope: LabelScope | null, colors: Float32Array | null) {
    this.scopes.push(scope);
    this.colors.push(colors);
  }
  frameAll() {
    this.frameAllCalls++;
  }
  frameSphere(center: Vec3, radius: number) {
    this.spheres.push({ center, radius });
  }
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
  /** 엔진이 이름표를 정했다고 알린다(카테고리 이름표 누르기 시험용) */
  emitLabels(labels: GalaxyLabel[]) {
    act(() => this.opts.callbacks.onLabels(labels));
  }
}

function setup(count = 300) {
  const api = createDemoApi(count);
  let engine: FakeEngine | null = null;
  const createEngine = (_host: HTMLElement, opts: EngineOptions) => (engine = new FakeEngine(opts));
  return { api, createEngine, engine: () => engine! };
}

async function topAndChild(api: GalaxyApi) {
  const g: Galaxy = await api.getGalaxy();
  const top = g.categories.find((c) => c.parent_id === null && g.categories.some((k) => k.parent_id === c.id))!;
  const child = g.categories.find((c) => c.parent_id === top.id && g.categories.some((k) => k.parent_id === c.id))!;
  return { g, top, child };
}

const legend = () => screen.getByRole("region", { name: ko.galaxy.legend.title });
const trail = () => screen.getByRole("navigation", { name: ko.categoryTrail.label });

describe("drilling into a category in the 3D galaxy", () => {
  it("legend click: flies to the cluster, dims the outside, swaps the legend to the children and writes ?category=", async () => {
    const { api, createEngine, engine } = setup();
    const { g, top } = await topAndChild(api);
    render(<GalaxyPage api={api} createEngine={createEngine} />);
    const row = await within(await screen.findByRole("region", { name: ko.galaxy.legend.title })).findByRole("button", { name: new RegExp(`^${top.name} 안으로`) });
    fireEvent.click(row);

    await waitFor(() => expect(window.location.search).toBe(`?category=${top.id}`));
    const e = engine();
    expect(e.spheres.at(-1)).toEqual({ center: top.center, radius: top.radius });
    // 바깥 별은 흐리게: 엔진에 넘긴 밝기 낮추기 표시가 바깥 별에만 1이다
    const h = e.highlights.at(-1)!;
    expect(h.dimMask).not.toBeNull();
    const inside = new Set(g.categories.filter((c) => c.id === top.id || c.parent_id === top.id || g.categories.find((p) => p.id === c.parent_id)?.parent_id === top.id).map((c) => c.id));
    g.stars.forEach((s, i) => expect(h.dimMask![i]).toBe(!s.pending && inside.has(s.category_id) ? 0 : 1));
    expect(DIM_OUTSIDE_FOCUS).toBeLessThan(0.3);
    // 범례: 바로 아래 카테고리들과 바로 든 자료 수
    const kids = g.categories.filter((c) => c.parent_id === top.id).map((c) => c.name);
    const names = within(legend()).getAllByRole("button", { name: /안으로 들어가기/ }).map((b) => b.textContent);
    for (const k of kids) expect(names.some((n) => n?.includes(k))).toBe(true);
    expect(within(legend()).getByText(ko.galaxy.drill.direct)).toBeInTheDocument();
    // 색과 이름표 범위가 엔진에 넘어갔다
    expect(e.colors.at(-1)).toBeInstanceOf(Float32Array);
    expect([...e.scopes.at(-1)!.categoryIds].sort()).toEqual(g.categories.filter((c) => c.parent_id === top.id).map((c) => c.id).sort());
    // 길 표시
    expect(within(trail()).getByText(top.name)).toHaveAttribute("aria-current", "page");
  });

  it("breadcrumb, Esc and back go up one level at a time; reload keeps the place", async () => {
    const { api, createEngine, engine } = setup();
    const { top, child } = await topAndChild(api);
    window.history.replaceState(null, "", `/galaxy?category=${child.id}`);
    const first = render(<GalaxyPage api={api} createEngine={createEngine} />);
    // 새로 고쳐도(주소에서 읽어) 그 카테고리다
    await waitFor(() => expect(within(trail()).getByText(child.name)).toHaveAttribute("aria-current", "page"));
    await waitFor(() => expect(engine().spheres.at(-1)?.radius).toBe(child.radius));

    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(window.location.search).toBe(`?category=${top.id}`));
    expect(within(trail()).getByText(top.name)).toHaveAttribute("aria-current", "page");

    fireEvent.click(within(trail()).getByRole("button", { name: ko.categoryTrail.all }));
    await waitFor(() => expect(window.location.search).toBe(""));
    expect(engine().frameAllCalls).toBeGreaterThan(0);
    expect(engine().highlights.at(-1)!.dimMask).toBeNull();

    // 뒤로 가기: 한 단계 전(= top)으로
    act(() => {
      window.history.back();
    });
    await waitFor(() => expect(window.location.search).toBe(`?category=${top.id}`));
    await waitFor(() => expect(within(trail()).getByText(top.name)).toHaveAttribute("aria-current", "page"));
    first.unmount();
  });

  it("category labels on the canvas are buttons that drill in", async () => {
    const { api, createEngine, engine } = setup();
    const { top } = await topAndChild(api);
    render(<GalaxyPage api={api} createEngine={createEngine} />);
    await screen.findByRole("region", { name: ko.galaxy.legend.title });
    await waitFor(() => expect(engine()).not.toBeNull());
    engine().emitLabels([{ key: `c${top.id}`, text: `${top.name} · 3`, x: 10, y: 10, kind: "category", depth: 0, categoryId: top.id }]);
    const labels = document.querySelector(".galaxy-labels") as HTMLElement;
    fireEvent.click(await within(labels).findByRole("button", { name: ko.galaxy.drill.enter.replace("{{name}}", top.name) }));
    await waitFor(() => expect(window.location.search).toBe(`?category=${top.id}`));
  });

  it("범례를 접어도 이름표와 길 표시로 들어가고 나올 수 있다", async () => {
    const { api, createEngine, engine } = setup();
    const { top } = await topAndChild(api);
    render(<GalaxyPage api={api} createEngine={createEngine} />);
    const toggle = within(await screen.findByRole("region", { name: ko.galaxy.legend.title })).getByRole("button", { name: ko.legendToggle.collapse });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(within(legend()).queryByRole("button", { name: /안으로 들어가기/ })).toBeNull();
    await waitFor(() => expect(engine()).not.toBeNull());
    engine().emitLabels([{ key: `c${top.id}`, text: `${top.name} · 3`, x: 10, y: 10, kind: "category", depth: 0, categoryId: top.id }]);
    const labels = document.querySelector(".galaxy-labels") as HTMLElement;
    fireEvent.click(await within(labels).findByRole("button", { name: ko.galaxy.drill.enter.replace("{{name}}", top.name) }));
    await waitFor(() => expect(window.location.search).toBe(`?category=${top.id}`));
    fireEvent.click(within(trail()).getByRole("button", { name: ko.categoryTrail.all }));
    await waitFor(() => expect(window.location.search).toBe(""));
    // 접힌 상태는 그대로다
    expect(within(legend()).getByRole("button", { name: ko.legendToggle.expand })).toHaveAttribute("aria-expanded", "false");
  });

  it("small clusters ask the engine to label every star title", async () => {
    const { api, createEngine, engine } = setup(120);
    const g = await api.getGalaxy();
    const leaf = g.categories.find((c) => !g.categories.some((k) => k.parent_id === c.id) && g.stars.some((s) => s.category_id === c.id))!;
    window.history.replaceState(null, "", `/galaxy?category=${leaf.id}`);
    render(<GalaxyPage api={api} createEngine={createEngine} />);
    await waitFor(() => expect(engine().scopes.at(-1)?.starIndices).toBeTruthy());
    const idx = engine().scopes.at(-1)!.starIndices!;
    expect(idx.length).toBe(g.stars.filter((s) => s.category_id === leaf.id && !s.pending).length);
    expect(idx.length).toBeLessThanOrEqual(40);
  });
});

describe("drilling in the 2D view and the list view", () => {
  it("clicking a circle zooms in, updates the shared focus, and the outside click goes back up", async () => {
    const { api } = setup(200);
    render(<GalaxyPage api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: ko.galaxy.view2d.view2d }));
    const view = await screen.findByTestId("galaxy-2d");
    const circle = view.querySelector('[data-testid="category"]:not([data-key="pending"])') as SVGElement;
    const key = circle.getAttribute("data-key")!;
    fireEvent.click(circle);
    expect(view).toHaveAttribute("data-focus", key);
    await waitFor(() => expect(window.location.search).toBe(`?category=${key.slice(1)}`));
    expect(within(trail()).getAllByRole("button")[0]).toHaveTextContent(ko.categoryTrail.all);
    fireEvent.click(view.querySelector("svg")!);
    expect(view).toHaveAttribute("data-focus", "root");
    await waitFor(() => expect(window.location.search).toBe(""));
  });

  it("the list shows only the documents inside the focused category", async () => {
    const { api } = setup(150);
    const { g, child } = await topAndChild(api);
    window.history.replaceState(null, "", `/galaxy?category=${child.id}`);
    render(<GalaxyPage api={api} />); // jsdom 에는 WebGL 이 없어 목록으로 열린다
    await screen.findByRole("heading", { name: /항목 목록/ });
    const inside = new Set(g.categories.filter((c) => c.id === child.id || c.parent_id === child.id).map((c) => c.id));
    const expected = g.stars.filter((s) => !s.pending && inside.has(s.category_id)).map((s) => s.title).sort();
    const shown = [...document.querySelectorAll(".galaxy-list-title")].map((n) => n.textContent).sort();
    expect(shown).toEqual(expected);
    expect(shown.length).toBeLessThan(g.stars.length);
  });
});
