import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

function seed() {
  const api = makeFake();
  const brand = api.addCategory({ name: "브랜드" });
  const d = api.seedDocument({ title: "원래 제목", summary: "원래 요약", row_version: 4, category_id: 1, body_markdown: "원래 본문" });
  return { api, brand, d };
}

describe("EditPage", () => {
  it("sends only changed fields with the row_version, then returns to the item", async () => {
    const { api, brand, d } = seed();
    renderApp(api, `/documents/${d.id}/edit`);
    const title = await screen.findByLabelText(ko.edit.titleLabel);
    expect(screen.getByRole("button", { name: ko.common.save })).toBeDisabled();
    await userEvent.clear(title);
    await userEvent.type(title, "새 제목");
    await userEvent.selectOptions(screen.getByLabelText(ko.edit.categoryLabel), String(brand.id));
    expect(screen.getByText(ko.edit.unsaved)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: ko.common.save }));

    await waitFor(() => expect(api.calls.some((c) => c.method === "updateDocument")).toBe(true));
    const call = api.calls.find((c) => c.method === "updateDocument")!;
    expect(call.args[1]).toEqual({ row_version: 4, title: "새 제목", category_id: brand.id });
    expect(api.documents[0].locks).toMatchObject({ title: true, category: true, summary: false });
    expect(await screen.findByRole("heading", { level: 1, name: "새 제목" })).toBeInTheDocument();
    // 저장한 뒤의 이동에는 "나갈까요?" 확인이 뜨지 않는다
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("refuses an empty title with a reason", async () => {
    const { api, d } = seed();
    renderApp(api, `/documents/${d.id}/edit`);
    await userEvent.clear(await screen.findByLabelText(ko.edit.titleLabel));
    expect(screen.getByRole("alert")).toHaveTextContent(ko.edit.titleRequired);
    expect(screen.getByRole("button", { name: ko.common.save })).toBeDisabled();
  });

  it("on 409 document.conflict shows both versions and lets the user keep the server's", async () => {
    const { api, d } = seed();
    renderApp(api, `/documents/${d.id}/edit`);
    const title = await screen.findByLabelText(ko.edit.titleLabel);
    await userEvent.clear(title);
    await userEvent.type(title, "내가 고친 제목");
    // 저장하기 전에 다른 곳에서 먼저 고쳤다
    api.bumpServerSide(d.id, { title: "서버에서 고친 제목" });
    await userEvent.click(screen.getByRole("button", { name: ko.common.save }));

    const dialog = await screen.findByRole("dialog", { name: ko.edit.conflict.title });
    expect(dialog).toHaveTextContent("내가 고친 제목");
    expect(dialog).toHaveTextContent("서버에서 고친 제목");
    await userEvent.click(within(dialog).getByRole("button", { name: ko.edit.conflict.useTheirs }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByLabelText(ko.edit.titleLabel)).toHaveValue("서버에서 고친 제목");
    expect(api.documents[0].title).toBe("서버에서 고친 제목"); // 내 내용으로 덮어쓰지 않았다
  });

  it("on 409 lets the user save their own version using the latest row_version", async () => {
    const { api, d } = seed();
    renderApp(api, `/documents/${d.id}/edit`);
    const title = await screen.findByLabelText(ko.edit.titleLabel);
    await userEvent.clear(title);
    await userEvent.type(title, "내가 고친 제목");
    api.bumpServerSide(d.id, { summary: "서버 요약" });
    await userEvent.click(screen.getByRole("button", { name: ko.common.save }));
    const dialog = await screen.findByRole("dialog", { name: ko.edit.conflict.title });
    await userEvent.click(within(dialog).getByRole("button", { name: ko.edit.conflict.useMine }));
    await waitFor(() => expect(api.documents[0].title).toBe("내가 고친 제목"));
    expect(api.documents[0].summary).toBe("서버 요약"); // 서버가 먼저 고친 다른 항목은 그대로
    const sent = api.calls.filter((c) => c.method === "updateDocument").map((c) => (c.args[1] as { row_version: number }).row_version);
    expect(sent).toEqual([4, 5]);
  });

  it("lets the user hand a locked field back to the AI", async () => {
    const { api } = seed();
    const d = api.seedDocument({ title: "잠긴 제목", locks: { title: true, summary: false, category: false }, row_version: 2 });
    renderApp(api, `/documents/${d.id}/edit`);
    await screen.findByLabelText(ko.edit.titleLabel);
    expect(screen.getByText(ko.edit.locked)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: ko.edit.unlockTitle }));
    await userEvent.click(screen.getByRole("button", { name: ko.common.save }));
    await waitFor(() => expect(api.documents.find((x) => x.id === d.id)!.locks.title).toBe(false));
    expect(api.calls.find((c) => c.method === "updateDocument")!.args[1]).toEqual({ row_version: 2, locks: { title: false } });
  });

  it("asks before leaving with unsaved changes", async () => {
    const { api, d } = seed();
    renderApp(api, `/documents/${d.id}/edit`);
    await userEvent.type(await screen.findByLabelText(ko.edit.titleLabel), "!");
    await userEvent.click(screen.getByRole("link", { name: ko.nav.home }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(ko.edit.leaveTitle);
    await userEvent.click(within(dialog).getByRole("button", { name: ko.edit.stay }));
    expect(screen.getByLabelText(ko.edit.titleLabel)).toHaveValue("원래 제목!");
    await userEvent.click(screen.getByRole("link", { name: ko.nav.home }));
    await userEvent.click(await screen.findByRole("button", { name: ko.edit.leave }));
    expect(await screen.findByText(ko.home.recent.title)).toBeInTheDocument();
  });
});
