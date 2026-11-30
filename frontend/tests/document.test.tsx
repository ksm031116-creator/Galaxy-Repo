import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

describe("DocumentPage", () => {
  it("shows a finished item: summary, keywords, category path, reason, locks and actions", async () => {
    const api = makeFake();
    const mkt = api.addCategory({ name: "마케팅" });
    const brand = api.addCategory({ name: "브랜드", parent_id: mkt.id, depth: 2 });
    const d = api.seedDocument({
      title: "브랜드 사례",
      summary: "요약 문장",
      keywords: ["브랜드", "리뉴얼"],
      category_id: brand.id,
      category_reason: "브랜드를 다뤄 분류",
      locks: { title: true, summary: false, category: true },
      body_markdown: "# 제목\n\n본문 **강조** 입니다.\n\n<script>alert(1)</script>\n\n<b>raw</b>",
      source_url: "https://news.example/a",
    });
    renderApp(api, `/documents/${d.id}`);
    expect(await screen.findByRole("heading", { level: 1, name: "브랜드 사례" })).toBeInTheDocument();

    const path = screen.getByRole("navigation", { name: ko.doc.category });
    expect(within(path).getByText("마케팅")).toBeInTheDocument();
    expect(within(path).getByText("브랜드")).toBeInTheDocument();
    expect(screen.getByText("요약 문장")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: ko.doc.keywords })).toHaveTextContent("리뉴얼");
    expect(screen.getByText("브랜드를 다뤄 분류")).toBeInTheDocument();
    // 직접 수정함: 제목과 카테고리만
    expect(screen.getAllByText(ko.doc.manual)).toHaveLength(2);
    expect(screen.getByText(ko.status.done)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: ko.doc.edit })).toHaveAttribute("href", `/documents/${d.id}/edit`);
    expect(screen.getByRole("link", { name: ko.doc.download })).toHaveAttribute("href", `/api/documents/${d.id}/original`);
    expect(screen.getByRole("button", { name: ko.doc.reanalyze })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: ko.doc.retryConvert })).not.toBeInTheDocument();

    // Markdown 은 그려지고 원문 HTML 은 그려지지 않는다
    expect(await screen.findByRole("heading", { level: 1, name: "제목" })).toBeInTheDocument();
    expect(screen.getByText("강조").tagName).toBe("STRONG");
    expect(document.querySelector(".prose-doc script")).toBeNull();
    expect(document.querySelector(".prose-doc b")).toBeNull();
    expect(screen.getByRole("link", { name: "https://news.example/a" })).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("shows a conversion failure with a translated reason and a retry button that works", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "깨진 파일", status: "convert_failed", status_detail: "convert.unsupported", summary: null, body_markdown: "" });
    renderApp(api, `/documents/${d.id}`);
    const note = await screen.findByTestId("status-note");
    expect(note).toHaveTextContent(ko.errors.convert.unsupported);
    expect(screen.getByText(ko.status.convert_failed)).toBeInTheDocument();
    expect(screen.getByText(ko.doc.bodyEmpty)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: ko.doc.retryConvert }));
    await waitFor(() => expect(api.calls.some((c) => c.method === "retry")).toBe(true));
  });

  it("shows a waiting-for-AI note with the reason code translated", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "대기", status: "waiting_ai", status_detail: "ai.no_token", summary: null });
    renderApp(api, `/documents/${d.id}`);
    expect(await screen.findByTestId("status-note")).toHaveTextContent(`${ko.doc.waitingNote}: ${ko.errors.ai.no_token}`);
    expect(screen.getByText(ko.doc.summaryEmpty)).toBeInTheDocument();
  });

  it("updates by itself while processing until it is done", async () => {
    const api = makeFake({ progressOnRead: true });
    const d = api.seedDocument({ title: "진행 중", status: "queued", summary: null });
    renderApp(api, `/documents/${d.id}`);
    expect(await screen.findByTestId("status-note")).toHaveTextContent(ko.doc.processingNote);
    await waitFor(() => expect(screen.queryByTestId("status-note")).not.toBeInTheDocument(), { timeout: 3000 });
    expect(screen.getByText("진행 중 요약")).toBeInTheDocument();
  });

  it("asks for confirmation before deleting, with Cancel as the default focus", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "지울 자료" });
    renderApp(api, `/documents/${d.id}`);
    await userEvent.click(await screen.findByRole("button", { name: ko.doc.delete }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(ko.doc.deleteBody.replace("{{title}}", "지울 자료"));
    expect(within(dialog).getByRole("button", { name: ko.common.cancel })).toHaveFocus();
    await userEvent.click(within(dialog).getByRole("button", { name: ko.common.cancel }));
    expect(api.documents[0].deleted_at).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: ko.doc.delete }));
    await userEvent.click(await screen.findByRole("button", { name: ko.doc.deleteConfirm }));
    await waitFor(() => expect(api.documents[0].deleted_at).not.toBeNull());
    expect(await screen.findByText(ko.home.recent.emptyTitle)).toBeInTheDocument();
  });

  it("shows a not-found state for a missing item", async () => {
    renderApp(makeFake(), "/documents/999");
    expect(await screen.findByText(ko.doc.notFound)).toBeInTheDocument();
  });
});
