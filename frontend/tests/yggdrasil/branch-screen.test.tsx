// 가지 화면(두 번째 화면부터): 누른 가지가 그대로 확대된 모습. 구슬 곁가지로 더 들어가고, 길 표시·뒤로 가기로 나온다.
import "./slow";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

/** 연구 › 복원력 › 시나리오 › 취약점·피싱, 연구 › 자율 지게차(마지막 단계). 연구 자체에는 바로 든 자료가 없다 */
function seed() {
  const api = makeFake();
  const research = api.addCategory({ name: "연구" });
  const resil = api.addCategory({ name: "복원력", parent_id: research.id });
  const scen = api.addCategory({ name: "시나리오", parent_id: resil.id });
  const vuln = api.addCategory({ name: "취약점", parent_id: scen.id });
  const phish = api.addCategory({ name: "피싱", parent_id: scen.id });
  const fork = api.addCategory({ name: "자율 지게차", parent_id: research.id });
  const v1 = api.seedDocument({ title: "CVE note", category_id: vuln.id, body_markdown: "a" });
  api.seedDocument({ title: "Phish kit", category_id: phish.id, body_markdown: "b" });
  api.seedDocument({ title: "Survey", category_id: resil.id, body_markdown: "c" });
  api.seedDocument({ title: "Forklift", category_id: fork.id, body_markdown: "d" });
  return { api, research, resil, scen, vuln, phish, fork, v1 };
}

function renderPage(api: FakeApi, path: string) {
  const Probe = () => <output data-testid="loc">{useLocation().search}</output>;
  const router = createMemoryRouter([{ path: "/yggdrasil", element: <><YggdrasilPage /><Probe /></> }], { initialEntries: [path] });
  render(<AppProviders api={api}><RouterProvider router={router} /></AppProviders>);
  return router;
}

const treeCalls = (api: FakeApi) => api.calls.filter((c) => c.method === "getYggTree").map((c) => c.args[0]);
const boughNames = () => screen.queryAllByTestId("ygg-bough").map((x) => x.getAttribute("title")!.split(" · ")[0]).sort();
const enterName = (name: string) => (n: string) => n.startsWith(ko.yggdrasil.overview.enter.replace("{{name}}", name).split("{{commits}}")[0]);
const trail = () => screen.getByRole("navigation", { name: ko.categoryTrail.label });

describe("가지 화면", () => {
  it("맨 위 카테고리: 곁가지는 모두 구슬(또는 마지막 단계)이고, 바로 든 자료가 없으면 마디가 없다", async () => {
    const { api, research, fork } = seed();
    renderPage(api, `/yggdrasil?category=${research.id}`);
    const canvas = await screen.findByTestId("ygg-canvas");
    expect(boughNames()).toEqual(["복원력", "자율 지게차"].sort());
    expect(canvas).toHaveAttribute("data-orbs", "1"); // 복원력만 더 들어갈 곳이 있다
    // 마디는 마지막 단계 곁가지(자율 지게차)의 자료뿐
    await waitFor(() => expect(canvas).toHaveAttribute("data-nodes", "1"));
    expect(treeCalls(api)).toEqual([{ direct_category_ids: [fork.id], max_per_category: 12 }]);
    // 곁가지 버튼은 첫 화면과 같은 문구
    expect(screen.getByRole("button", { name: enterName("복원력") })).toHaveAttribute("aria-label", expect.stringMatching(/변경 \d+건$/));
  });

  it("곁가지가 모두 구슬이고 바로 든 자료도 없으면 나무 자료를 청하지 않고 마디도 없다", async () => {
    const api = makeFake();
    const parent = api.addCategory({ name: "위" });
    const scen = api.addCategory({ name: "시나리오", parent_id: parent.id });
    const a = api.addCategory({ name: "취약점", parent_id: scen.id });
    api.seedDocument({ title: "A", category_id: a.id, body_markdown: "a" });
    renderPage(api, `/yggdrasil?category=${parent.id}`);
    const canvas = await screen.findByTestId("ygg-canvas");
    expect(boughNames()).toEqual(["시나리오"]);
    expect(canvas).toHaveAttribute("data-orbs", "1");
    expect(canvas).toHaveAttribute("data-nodes", "0");
    expect(treeCalls(api)).toEqual([]);
    expect(screen.queryByRole("list", { name: ko.yggdrasil.legend.title })).toBeNull(); // 마디가 없으면 범례도 없다
  });

  it("마지막 단계에서는 곁가지 없이 마디만 있다", async () => {
    const { api, vuln } = seed();
    renderPage(api, `/yggdrasil?category=${vuln.id}`);
    const canvas = await screen.findByTestId("ygg-canvas");
    await waitFor(() => expect(canvas).toHaveAttribute("data-nodes", "1"));
    expect(canvas).toHaveAttribute("data-boughs", "0");
    expect(screen.getByTestId("ygg-branch-title")).toHaveTextContent("취약점");
    expect(treeCalls(api)).toEqual([{ direct_category_ids: [vuln.id], max_per_category: 80 }]);
    expect(screen.getByRole("list", { name: ko.yggdrasil.legend.title })).toBeInTheDocument();
  });

  it("곁가지 버튼으로 더 들어가고, 길 표시와 뒤로 가기로 나온다", async () => {
    const { api, research, resil, scen } = seed();
    const router = renderPage(api, `/yggdrasil?category=${research.id}`);
    await screen.findByTestId("ygg-canvas");
    await userEvent.click(screen.getByRole("button", { name: enterName("복원력") }));
    await waitFor(() => expect(screen.getByTestId("loc").textContent).toContain(`category=${resil.id}`));
    await waitFor(() => expect(boughNames()).toEqual(["시나리오"]));
    await userEvent.click(screen.getByRole("button", { name: enterName("시나리오") }));
    await waitFor(() => expect(boughNames()).toEqual(["취약점", "피싱"].sort()));
    expect(within(trail()).getByText("시나리오")).toHaveAttribute("aria-current", "page");
    // 길 표시로 두 단계 위(연구)
    await userEvent.click(within(trail()).getByRole("button", { name: "연구" }));
    await waitFor(() => expect(boughNames()).toEqual(["복원력", "자율 지게차"].sort()));
    // 뒤로 가기: 다시 시나리오
    await act(() => router.navigate(-1));
    await waitFor(() => expect(screen.getByTestId("loc").textContent).toContain(`category=${scen.id}`));
    await waitFor(() => expect(boughNames()).toEqual(["취약점", "피싱"].sort()));
  });

  it("저장 공간 카드는 첫 화면에만 있다", async () => {
    const { api, research } = seed();
    const router = renderPage(api, "/yggdrasil");
    expect(await screen.findByTestId("ygg-storage")).toBeInTheDocument();
    await act(() => router.navigate(`/yggdrasil?category=${research.id}`));
    await screen.findByTestId("ygg-canvas");
    expect(screen.queryByTestId("ygg-storage")).toBeNull();
  });
});

describe("가지 화면의 움직임", () => {
  it("움직임 줄이기면 곁가지를 누르는 즉시 들어간다(확대 움직임 없음)", async () => {
    const { api, research, resil } = seed();
    renderPage(api, `/yggdrasil?category=${research.id}`);
    const canvas = await screen.findByTestId("ygg-canvas");
    await userEvent.click(screen.getByRole("button", { name: enterName("복원력") }));
    expect(canvas).toHaveAttribute("data-zooming", "false");
    expect(screen.getByTestId("loc").textContent).toContain(`category=${resil.id}`);
  });

  it("움직임이 허용되면 누른 가지 쪽으로 커진 뒤(0.45초) 들어가고, 도중의 연타는 무시한다", async () => {
    motion(false);
    const { api, research, resil, fork } = seed();
    renderPage(api, `/yggdrasil?category=${research.id}`);
    const canvas = await screen.findByTestId("ygg-canvas");
    await userEvent.click(screen.getByRole("button", { name: enterName("복원력") }));
    expect(canvas).toHaveAttribute("data-zooming", "true");
    expect(screen.getByTestId("loc").textContent).not.toContain(`category=${resil.id}`);
    fireEvent.click(screen.getByRole("button", { name: enterName("자율 지게차") })); // 연타(확대 중에는 버튼이 포인터를 받지 않지만 키보드 등으로 눌려도): 무시
    await waitFor(() => expect(screen.getByTestId("loc").textContent).toContain(`category=${resil.id}`));
    expect(screen.getByTestId("loc").textContent).not.toContain(`category=${fork.id}`);
  });
});
