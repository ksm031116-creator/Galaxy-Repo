// Yggdrasil Diff 에서 큰 가지 이름표를 눌러 카테고리로 들어가기와 길 표시(FR118). 카테고리 고르기(select)와 같은 상태다.
import "./slow";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppProviders } from "../../src/app/App";
import ko from "../../src/locales/ko/common.json";
import type { FakeApi } from "../../src/shared/api/fake";
import { YggdrasilPage } from "../../src/yggdrasil/YggdrasilPage";
import { makeFake } from "../helpers";

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch {
    // 저장소가 없어도 시험은 돈다
  }
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
  window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as unknown as typeof window.matchMedia;
});
afterEach(() => vi.restoreAllMocks());

/** 연구 › 자율 지게차 › 논문, 학습 */
function seed() {
  const api = makeFake();
  const research = api.addCategory({ name: "연구" });
  const forklift = api.addCategory({ name: "자율 지게차", parent_id: research.id });
  const papers = api.addCategory({ name: "논문", parent_id: forklift.id });
  const study = api.addCategory({ name: "학습" });
  api.seedDocument({ title: "Paper", category_id: papers.id, body_markdown: "a" });
  api.seedDocument({ title: "Plan", category_id: forklift.id, body_markdown: "b" });
  api.seedDocument({ title: "Note", category_id: research.id, body_markdown: "c" });
  api.seedDocument({ title: "Lecture", category_id: study.id, body_markdown: "d" });
  return { api, research, forklift, papers, study };
}

const treeCalls = (api: FakeApi) => api.calls.filter((c) => c.method === "getYggTree").map((c) => c.args[0]);
const trail = () => screen.getByRole("navigation", { name: ko.categoryTrail.label });
/** 첫 화면(카테고리 나무)의 카테고리 버튼: "{이름} 가지로 들어가기, 변경 N건" */
const branchButton = (name: string) => screen.findByRole("button", { name: (n) => n.startsWith(ko.yggdrasil.overview.enter.replace("{{name}}", name).split("{{commits}}")[0]) });
/** 가지 화면의 곁가지 버튼 이름(첫 화면과 같은 문구 키) */
const boughNames = () => screen.queryAllByTestId("ygg-bough").map((x) => x.getAttribute("title")!.split(" · ")[0]).sort();
const boughButton = (name: string) => screen.findByRole("button", { name: (n) => n.startsWith(ko.yggdrasil.overview.enter.replace("{{name}}", name).split("{{commits}}")[0]) && n !== "" });

function renderPage(api: FakeApi, path = "/yggdrasil") {
  const Probe = () => <output data-testid="loc">{useLocation().search}</output>;
  const router = createMemoryRouter([{ path: "/yggdrasil", element: <><YggdrasilPage /><Probe /></> }], { initialEntries: [path] });
  render(<AppProviders api={api}><RouterProvider router={router} /></AppProviders>);
}

describe("Yggdrasil drill-down", () => {
  it("clicking a bough label enters that category: tree, log, select and address follow", async () => {
    const { api, research, forklift, papers } = seed();
    renderPage(api);
    // 첫 화면은 카테고리 나무: 큰 가지(연구)를 누르면 짧게 확대한 뒤 들어간다
    await screen.findByTestId("ygg-overview");
    await userEvent.click(await branchButton("연구"));
    // 연구에 바로 든 자료만 청한다(자율 지게차는 아래가 더 있어 구슬 곁가지)
    await waitFor(() => expect(treeCalls(api)).toContainEqual({ direct_category_ids: [research.id], max_per_category: 12 }));
    await waitFor(() => expect(boughNames()).toEqual(["자율 지게차"]));
    expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-orbs", "1");
    await waitFor(() => expect(screen.getByTestId("loc").textContent).toContain(`category=${research.id}`)); // 확대 움직임 뒤에 들어가 주소가 조금 늦게 바뀐다
    expect(screen.getByLabelText(ko.yggdrasil.log.filterCategory)).toHaveValue(String(research.id));
    expect(within(trail()).getByText("연구")).toHaveAttribute("aria-current", "page");

    // 한 단계 더: 자율 지게차
    await userEvent.click(await boughButton("자율 지게차"));
    await waitFor(() => expect(treeCalls(api)).toContainEqual({ direct_category_ids: [forklift.id, papers.id], max_per_category: 12 }));
    expect(within(trail()).getAllByRole("button").map((b) => b.textContent)).toEqual([ko.categoryTrail.all, "연구"]);
    expect(within(trail()).getByText("자율 지게차")).toHaveAttribute("aria-current", "page");
  });

  it("the breadcrumb goes back up and agrees with the select", async () => {
    const { api, research, forklift } = seed();
    renderPage(api, `/yggdrasil?category=${forklift.id}`);
    await screen.findByTestId("ygg-canvas");
    await waitFor(() => expect(within(trail()).getByText("자율 지게차")).toHaveAttribute("aria-current", "page"));
    await userEvent.click(within(trail()).getByRole("button", { name: "연구" }));
    await waitFor(() => expect(screen.getByLabelText(ko.yggdrasil.log.filterCategory)).toHaveValue(String(research.id)));
    await waitFor(() => expect(treeCalls(api).at(-1)).toEqual({ direct_category_ids: [research.id], max_per_category: 12 }));

    // select 로 바꾸면 길 표시도 바뀐다
    await userEvent.selectOptions(screen.getByLabelText(ko.yggdrasil.log.filterCategory), "");
    await waitFor(() => expect(within(trail()).getByText(ko.categoryTrail.all)).toHaveAttribute("aria-current", "page"));
    expect(screen.getByTestId("loc").textContent).not.toContain("category=");
  });

  // 마디 범례는 카테고리 안(변경 마디 나무)에만 있다. 첫 화면에는 마디가 없어 범례도 없다
  it("범례를 접어도 이름표로 들어가고, 다시 열어도 범례는 접힌 채다", async () => {
    const { api, research, forklift, papers } = seed();
    renderPage(api, `/yggdrasil?category=${research.id}`);
    await screen.findByTestId("ygg-canvas");
    await userEvent.click(screen.getByRole("button", { name: ko.legendToggle.collapse }));
    expect(screen.queryByRole("list", { name: ko.yggdrasil.legend.title })).toBeNull();
    await userEvent.click(await boughButton("자율 지게차"));
    await waitFor(() => expect(treeCalls(api)).toContainEqual({ direct_category_ids: [forklift.id, papers.id], max_per_category: 12 }));
    cleanup();
    renderPage(api, `/yggdrasil?category=${research.id}`);
    await screen.findByTestId("ygg-canvas");
    expect(screen.getByRole("button", { name: ko.legendToggle.expand })).toHaveAttribute("aria-expanded", "false");
  });

  it("a leaf category shows one branch with its documents", async () => {
    const { api, papers } = seed();
    renderPage(api, `/yggdrasil?category=${papers.id}`);
    await screen.findByTestId("ygg-canvas");
    // 마지막 단계: 곁가지 없이 자료 잔가지만, 이름은 큰 알약에
    await waitFor(() => expect(screen.getByTestId("ygg-branch-title")).toHaveTextContent("논문"));
    expect(boughNames()).toEqual([]);
    expect(screen.getByTestId("ygg-canvas")).toHaveAttribute("data-nodes", "1");
    expect(within(trail()).getAllByRole("button").map((b) => b.textContent)).toEqual([ko.categoryTrail.all, "연구", "자율 지게차"]);
  });
});
