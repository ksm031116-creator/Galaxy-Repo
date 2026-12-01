// 독립 검토에서 찾은 Yggdrasil Diff 화면 동작 문제(뒤로 가기, 첫 화면의 불필요한 배치 등)
import "./slow";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppProviders } from "../../src/app/App";
import ko from "../../src/locales/ko/common.json";
import type { FakeApi } from "../../src/shared/api/fake";
import { YggdrasilPage } from "../../src/yggdrasil/YggdrasilPage";
import { makeFake } from "../helpers";

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };

function motion(reduce: boolean) {
  window.matchMedia = ((q: string) => ({ matches: reduce && q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as unknown as typeof window.matchMedia;
}

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch {
    // 저장소가 없어도 시험은 돈다
  }
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
  motion(true);
});
afterEach(() => vi.restoreAllMocks());

async function seed() {
  const api = makeFake();
  const forest = api.addCategory({ name: "숲" });
  const oak = api.addCategory({ name: "참나무", parent_id: forest.id });
  const sea = api.addCategory({ name: "바다" });
  api.seedDocument({ title: "Acorn", category_id: oak.id, body_markdown: "a" });
  api.seedDocument({ title: "Wave", category_id: sea.id, body_markdown: "c" });
  return { api, forest, oak, sea };
}

function renderPage(api: FakeApi, path = "/yggdrasil") {
  const Probe = () => <output data-testid="loc">{useLocation().search}</output>;
  const router = createMemoryRouter([{ path: "/yggdrasil", element: <><YggdrasilPage /><Probe /></> }], { initialEntries: [path] });
  render(<AppProviders api={api}><RouterProvider router={router} /></AppProviders>);
  return router;
}

const enterName = (name: string) => (n: string) => n.startsWith(ko.yggdrasil.overview.enter.replace("{{name}}", name).split("{{commits}}")[0]);

describe("Yggdrasil Diff: 뒤로·앞으로 가기", () => {
  it("가지로 들어간 뒤 뒤로 가면 첫 화면, 앞으로 가면 다시 확대 화면", async () => {
    const { api, forest } = await seed();
    const router = renderPage(api);
    await userEvent.click(await screen.findByRole("button", { name: enterName("숲") }));
    expect(await screen.findByTestId("ygg-canvas")).toBeInTheDocument();
    expect(screen.getByTestId("loc").textContent).toContain(`category=${forest.id}`);

    await act(() => router.navigate(-1));
    expect(await screen.findByTestId("ygg-overview")).toBeInTheDocument();
    expect(screen.queryByTestId("ygg-canvas")).toBeNull();
    expect(screen.getByTestId("loc").textContent).not.toContain("category=");

    await act(() => router.navigate(1));
    expect(await screen.findByTestId("ygg-canvas")).toBeInTheDocument();
    expect(screen.getByTestId("loc").textContent).toContain(`category=${forest.id}`);
    await waitFor(() => expect(screen.getByLabelText(ko.yggdrasil.log.filterCategory)).toHaveValue(String(forest.id)));
  });

  it("주소의 ?category= 가 바뀌면(같은 페이지 안 이동) 화면이 따라간다", async () => {
    const { api, forest, sea } = await seed();
    const router = renderPage(api, `/yggdrasil?category=${forest.id}`);
    await screen.findByTestId("ygg-canvas");
    await act(() => router.navigate(`/yggdrasil?category=${sea.id}`));
    await waitFor(() => expect(screen.getByLabelText(ko.yggdrasil.log.filterCategory)).toHaveValue(String(sea.id)));
    await waitFor(() => expect(api.calls.some((c) => c.method === "getYggTree" && JSON.stringify(c.args).includes(`"category_id":${sea.id}`))).toBe(true));
  });
});
