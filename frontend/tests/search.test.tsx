import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

function seed() {
  const api = makeFake();
  const cat = api.addCategory({ name: "브랜드" });
  api.seedDocument({
    title: "브랜드 리뉴얼 사례 모음",
    summary: "세 줄 요약",
    body_markdown: "# 사례\n\n리뉴얼 전후의 브랜드 인지도를 비교한 사례입니다.",
    category_id: cat.id,
  });
  api.seedDocument({ title: "기타 자료", summary: "무관한 요약", body_markdown: "전혀 다른 이야기" });
  return api;
}

describe("SearchPage results", () => {
  it("shows title, summary, category, highlighted excerpt and an open-original link", async () => {
    renderApp(seed(), "/search?q=브랜드");
    const card = (await screen.findByRole("link", { name: "브랜드 리뉴얼 사례 모음" })).closest("li")!;
    expect(card).toHaveTextContent("세 줄 요약");
    expect(card).toHaveTextContent("브랜드"); // 카테고리 배지
    const marks = card.querySelectorAll("mark");
    expect(marks.length).toBeGreaterThan(0);
    expect(marks[0]).toHaveTextContent("브랜드");
    const open = within(card).getByRole("link", { name: new RegExp(ko.search.openOriginal) });
    expect(open).toHaveAttribute("href", expect.stringMatching(/^\/documents\/\d+$/));
    expect(screen.queryByText("기타 자료")).not.toBeInTheDocument();
    expect(screen.queryByTestId("keyword-only")).not.toBeInTheDocument();
  });

  it("tells the user when only keyword search was possible", async () => {
    const api = seed();
    api.options.semanticAvailable = false;
    renderApp(api, "/search?q=브랜드");
    expect(await screen.findByTestId("keyword-only")).toHaveTextContent(ko.search.keywordOnly);
    expect(await screen.findByRole("link", { name: "브랜드 리뉴얼 사례 모음" })).toBeInTheDocument();
  });

  it("shows the searched words and a hint when nothing matches", async () => {
    renderApp(seed(), "/search?q=존재하지않는말");
    expect(await screen.findByText(ko.search.noResults.replace("{{query}}", "존재하지않는말"))).toBeInTheDocument();
    expect(screen.getByText(ko.search.noResultsHelp)).toBeInTheDocument();
  });

  it("asks for a query when there is none", async () => {
    renderApp(seed(), "/search");
    expect(await screen.findByText(ko.search.emptyQuery)).toBeInTheDocument();
  });

  it("filters by category through the API", async () => {
    const api = seed();
    renderApp(api, "/search?q=사례");
    await screen.findByRole("link", { name: "브랜드 리뉴얼 사례 모음" });
    const select = screen.getByLabelText(ko.doc.category);
    await userEvent.selectOptions(select, "브랜드");
    await waitFor(() => expect(api.calls.some((c) => c.method === "search" && (c.args[1] as { category_id?: number }).category_id)).toBe(true));
  });
});

describe("AI answer panel", () => {
  it("posts the question, waits for the job, and shows the answer with citations that link to documents", async () => {
    const api = seed();
    renderApp(api, "/search?q=브랜드&ask=1");
    const panel = await screen.findByRole("region", { name: ko.answer.title });
    expect(await within(panel).findByText(ko.answer.asking.replace("…", ""), { exact: false })).toBeInTheDocument();
    const answer = await within(panel).findByTestId("answer-text", {}, { timeout: 3000 });
    expect(answer).toHaveTextContent("보관된 자료");
    const link = within(panel).getByRole("link", { name: "브랜드 리뉴얼 사례 모음" });
    expect(link).toHaveAttribute("href", expect.stringMatching(/^\/documents\/\d+$/));
    expect(within(panel).getByText(ko.answer.sources.replace("{{count}}", "1"))).toBeInTheDocument();
    expect(api.calls.filter((c) => c.method === "requestAnswer")).toHaveLength(1);
    expect(api.calls.filter((c) => c.method === "getJob").length).toBeGreaterThanOrEqual(2);
  });

  it("shows the not-found state (and never a guess) when found is false", async () => {
    renderApp(seed(), "/search?q=달%20뒷면&ask=1");
    const panel = await screen.findByRole("region", { name: ko.answer.title });
    expect(await within(panel).findByTestId("answer-not-found", {}, { timeout: 3000 })).toHaveTextContent(ko.answer.notFoundTitle);
    expect(within(panel).queryByTestId("answer-text")).not.toBeInTheDocument();
  });

  it("shows the unavailable state on 503 ai.unavailable while search results still work", async () => {
    const api = seed();
    api.options.aiAvailable = false;
    renderApp(api, "/search?q=브랜드&ask=1");
    const panel = await screen.findByRole("region", { name: ko.answer.title });
    expect(await within(panel).findByTestId("answer-unavailable")).toHaveTextContent(ko.answer.unavailableTitle);
    expect(await screen.findByRole("link", { name: "브랜드 리뉴얼 사례 모음" })).toBeInTheDocument();
  });

  it("waits for the user to ask when not started automatically", async () => {
    const api = seed();
    renderApp(api, "/search?q=브랜드");
    await userEvent.click(await screen.findByRole("button", { name: ko.answer.ask }));
    await screen.findByTestId("answer-text", {}, { timeout: 3000 });
  });
});

describe("status banner", () => {
  it("explains why AI organizing is waiting", async () => {
    const api = makeFake({ aiAvailable: false, aiReason: "ai.no_token" });
    renderApp(api);
    const banner = await screen.findByTestId("ai-banner");
    expect(banner).toHaveTextContent(ko.banner.aiWaiting.replace("{{reason}}", ko.errors.ai.no_token));
  });

  it("shows nothing when AI is available", async () => {
    renderApp(makeFake());
    await screen.findByText(ko.home.recent.emptyTitle);
    expect(screen.queryByTestId("ai-banner")).not.toBeInTheDocument();
  });
});
