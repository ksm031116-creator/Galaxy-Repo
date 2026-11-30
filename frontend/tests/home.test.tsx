import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { file, makeFake, renderApp } from "./helpers";

describe("HomePage upload", () => {
  it("shows a result for each file: created, duplicate, in_trash and rejected", async () => {
    const api = makeFake();
    // 이미 있는 자료와 휴지통에 있는 자료를 미리 올려 둔다
    await api.uploadFiles([file("dup.pdf", 5), file("gone.pdf", 6)]);
    await api.deleteDocument(api.documents.find((d) => d.original_name === "gone.pdf")!.id);
    renderApp(api);

    const input = await screen.findByLabelText(ko.home.drop.pickLabel);
    await userEvent.upload(input, [file("new.pdf", 7), file("dup.pdf", 5), file("gone.pdf", 6), file("empty.pdf", 0), file("huge.pdf", 101 * 1024 * 1024)]);

    const list = await screen.findByRole("list", { name: ko.home.drop.listLabel });
    // 한 번에 5개를 올렸고 화면은 최근 5개를 보여 준다
    await waitFor(() => expect(within(list).queryByText(ko.home.drop.uploading)).not.toBeInTheDocument());
    expect(within(list).getByText("new.pdf").closest("li")).toHaveTextContent(ko.home.upload.created);
    expect(within(list).getByText("dup.pdf").closest("li")).toHaveTextContent(ko.home.upload.duplicate);
    expect(within(list).getByText("gone.pdf").closest("li")).toHaveTextContent(ko.home.upload.in_trash);
    expect(within(list).getByText("empty.pdf").closest("li")).toHaveTextContent(ko.home.upload.rejected);
    expect(within(list).getByText("empty.pdf").closest("li")).toHaveTextContent(ko.errors.upload.empty);
    expect(within(list).getByText("huge.pdf").closest("li")).toHaveTextContent(ko.errors.upload.too_large);
    // 중복 자료에는 기존 자료로 가는 링크가 있다
    expect(within(list).getAllByRole("link", { name: ko.home.upload.openExisting }).length).toBeGreaterThanOrEqual(1);
  });

  it("highlights the whole window while files are dragged and uploads dropped files", async () => {
    const api = makeFake();
    renderApp(api);
    await screen.findByLabelText(ko.home.drop.pickLabel);
    const dt = { types: ["Files"], files: [file("dropped.md", 3, "text/markdown")] };
    fireEvent.dragEnter(window, { dataTransfer: dt });
    expect(await screen.findByTestId("drop-overlay")).toHaveTextContent(ko.home.drop.overlay);
    fireEvent.drop(window, { dataTransfer: dt });
    await waitFor(() => expect(screen.queryByTestId("drop-overlay")).not.toBeInTheDocument());
    const list = await screen.findByRole("list", { name: ko.home.drop.listLabel });
    await waitFor(() => expect(within(list).getByText("dropped.md").closest("li")).toHaveTextContent(ko.home.upload.created));
    expect(api.documents.map((d) => d.original_name)).toContain("dropped.md");
  });

  it("ignores drags that are not files", async () => {
    renderApp(makeFake());
    await screen.findByLabelText(ko.home.drop.pickLabel);
    fireEvent.dragEnter(window, { dataTransfer: { types: ["text/plain"], files: [] } });
    expect(screen.queryByTestId("drop-overlay")).not.toBeInTheDocument();
  });

  it("offers retry when the whole upload request fails", async () => {
    const api = makeFake();
    renderApp(api);
    const input = await screen.findByLabelText(ko.home.drop.pickLabel);
    api.failNext = { method: "uploadFiles", error: new Error("net") as never };
    await userEvent.upload(input, file("a.pdf", 4));
    const list = await screen.findByRole("list", { name: ko.home.drop.listLabel });
    await waitFor(() => expect(within(list).getByText("a.pdf").closest("li")).toHaveTextContent(ko.home.upload.failed));
    await userEvent.click(within(list).getByRole("button", { name: ko.common.retry }));
    await waitFor(() => expect(within(list).getByText("a.pdf").closest("li")).toHaveTextContent(ko.home.upload.created));
  });
});

describe("HomePage add url / memo", () => {
  it("shows the translated reason for an invalid or blocked address", async () => {
    renderApp(makeFake());
    const box = await screen.findByLabelText(ko.home.add.urlLabel);
    await userEvent.type(box, "not a url");
    await userEvent.click(screen.getByRole("button", { name: ko.home.add.urlSubmit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(ko.errors.url.invalid);
    await userEvent.clear(box);
    await userEvent.type(box, "http://localhost/x");
    await userEvent.click(screen.getByRole("button", { name: ko.home.add.urlSubmit }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(ko.errors.url.blocked));
  });

  it("adds an article address and lists it", async () => {
    const api = makeFake();
    renderApp(api);
    await userEvent.type(await screen.findByLabelText(ko.home.add.urlLabel), "https://news.example/a");
    await userEvent.click(screen.getByRole("button", { name: ko.home.add.urlSubmit }));
    expect(await screen.findByText("news.example")).toBeInTheDocument();
    expect(api.documents[0].kind).toBe("url");
  });

  it("saves a memo, and refuses an empty one with a reason", async () => {
    const api = makeFake();
    renderApp(api);
    await userEvent.click(await screen.findByRole("tab", { name: ko.home.add.tabMemo }));
    await userEvent.click(screen.getByRole("button", { name: ko.home.add.memoSubmit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(ko.errors.memo.empty);
    await userEvent.type(screen.getByLabelText(ko.home.add.memoLabel), "회의에서 정한 것");
    await userEvent.click(screen.getByRole("button", { name: ko.home.add.memoSubmit }));
    await waitFor(() => expect(api.documents).toHaveLength(1));
    expect(api.documents[0].kind).toBe("memo");
  });
});

describe("HomePage list and status polling", () => {
  it("shows the empty state, then updates a processing item until it is done", async () => {
    const empty = makeFake();
    const { unmount } = renderApp(empty);
    expect(await screen.findByText(ko.home.recent.emptyTitle)).toBeInTheDocument();
    unmount();

    const api = makeFake({ progressOnRead: true });
    api.seedDocument({ title: "처리 중 자료", status: "queued", summary: null });
    renderApp(api);
    const row = () => screen.getByText("처리 중 자료").closest("li")!;
    await screen.findByText("처리 중 자료");
    expect(row()).not.toHaveTextContent(ko.status.done);
    // 상태는 읽을 때마다 한 단계씩 진행하므로 화면이 알아서 다시 물어 갱신해야 한다
    await waitFor(() => expect(row()).toHaveTextContent(ko.status.done), { timeout: 3000 });
    expect(api.calls.filter((c) => c.method === "listDocuments").length).toBeGreaterThan(2);
  });

  it("puts processing items first and shows the failure reason", async () => {
    const api = makeFake();
    api.seedDocument({ title: "끝난 자료", status: "done" });
    api.seedDocument({ title: "깨진 자료", status: "convert_failed", status_detail: "convert.unsupported" });
    api.seedDocument({ title: "진행 자료", status: "converting" });
    renderApp(api);
    const list = await screen.findByRole("list", { name: ko.home.recent.title });
    const titles = within(list).getAllByRole("link", { name: /자료$/ }).filter((a) => a.getAttribute("href")?.match(/^\/documents\/\d+$/));
    expect(titles[0]).toHaveTextContent("진행 자료");
    expect(list).toHaveTextContent(ko.errors.convert.unsupported);
  });
});

describe("HomePage grouped by category (FR36)", () => {
  it("groups by category and shows only that category's items when one is chosen", async () => {
    const api = makeFake();
    const brand = api.addCategory({ name: "브랜드" });
    const sci = api.addCategory({ name: "천문학" });
    api.seedDocument({ title: "로고 사례", category_id: brand.id });
    api.seedDocument({ title: "광고 사례", category_id: brand.id });
    api.seedDocument({ title: "은하 이론", category_id: sci.id });
    renderApp(api);

    await userEvent.click(await screen.findByRole("tab", { name: ko.home.recent.viewGrouped }));
    const grid = await screen.findByRole("list", { name: ko.home.grouped.categoryLabel });
    expect(within(grid).getByText("브랜드").closest("button")).toHaveTextContent(ko.home.grouped.count.replace("{{count}}", "2"));
    expect(within(grid).getByText("천문학").closest("button")).toHaveTextContent(ko.home.grouped.count.replace("{{count}}", "1"));

    await userEvent.click(within(grid).getByText("브랜드"));
    expect(await screen.findByText("로고 사례")).toBeInTheDocument();
    expect(screen.getByText("광고 사례")).toBeInTheDocument();
    expect(screen.queryByText("은하 이론")).not.toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "listDocuments" && (c.args[0] as { category_id?: number }).category_id === brand.id)).toBe(true);

    await userEvent.click(screen.getByRole("button", { name: ko.home.grouped.all }));
    await waitFor(() => expect(screen.queryByText("로고 사례")).not.toBeInTheDocument());
  });

  it("opens straight into a category from the category link", async () => {
    const api = makeFake();
    const c = api.addCategory({ name: "마케팅" });
    api.seedDocument({ title: "캠페인", category_id: c.id });
    api.seedDocument({ title: "다른 것" });
    renderApp(api, `/?category=${c.id}`);
    expect(await screen.findByText("캠페인")).toBeInTheDocument();
    expect(screen.queryByText("다른 것")).not.toBeInTheDocument();
  });
});

describe("search box on Home", () => {
  it("goes to the search screen with the query", async () => {
    const api = makeFake();
    api.seedDocument({ title: "브랜드 자료", body_markdown: "브랜드 전략" });
    renderApp(api);
    await userEvent.type(await screen.findByLabelText(ko.home.searchLabel), "브랜드{Enter}");
    expect(await screen.findByRole("heading", { name: new RegExp(ko.search.resultsFor.replace("{{query}}", "브랜드")) })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "브랜드 자료" })).toBeInTheDocument();
  });
});
