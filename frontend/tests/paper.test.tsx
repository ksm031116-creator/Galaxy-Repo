import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { file, makeFake, renderApp } from "./helpers";

async function addViaHome(api = makeFake(), url = "https://arxiv.org/abs/2401.00001") {
  renderApp(api);
  await userEvent.click(await screen.findByRole("tab", { name: ko.home.add.tabPaper }));
  await userEvent.type(screen.getByLabelText(ko.home.add.paperLabel), url);
  await userEvent.click(screen.getByRole("button", { name: ko.home.add.paperSubmit }));
  return api;
}

describe("paper import (home)", () => {
  it("posts the address to /api/papers and shows the new item in the list like other uploads", async () => {
    const api = await addViaHome();
    expect(await screen.findByText("Paper 2401.00001")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "addPaper")?.args[0]).toBe("https://arxiv.org/abs/2401.00001");
    expect(api.documents[0].kind).toBe("paper");
  });

  it("shows the translated reason for a bad address", async () => {
    await addViaHome(makeFake(), "not a url");
    expect(await screen.findByText(ko.errors.url.invalid)).toBeInTheDocument();
  });
});

describe("paper block in the document view", () => {
  it("shows title, authors, year, venue, DOI and links, the open-access badge and the licence", async () => {
    const api = makeFake();
    const { document } = await api.addPaper("https://arxiv.org/abs/2401.00001");
    renderApp(api, `/documents/${document.id}`);
    const block = await screen.findByTestId("paper-block");
    expect(block).toHaveTextContent("Paper 2401.00001");
    expect(block).toHaveTextContent("Kim, Lee");
    expect(block).toHaveTextContent("2024");
    expect(block).toHaveTextContent("arXiv");
    expect(block.querySelector('a[href="https://doi.org/10.48550/arXiv.2401.00001"]')).not.toBeNull();
    expect(block.querySelector('a[href="https://arxiv.org/pdf/2401.00001"]')).not.toBeNull();
    expect(block.querySelector('[data-open-access="true"]')).toHaveTextContent(ko.papers.openAccess);
    expect(block).toHaveTextContent("CC BY 4.0");
    expect(screen.queryByTestId("paper-no-oa")).not.toBeInTheDocument();
  });

  it("without a free copy: explains that only free copies are downloaded and lets the user upload the PDF", async () => {
    const api = makeFake();
    const { document } = await api.addPaper("https://example.org/closed-paper");
    for (let i = 0; i < 5; i++) api.advance();
    renderApp(api, `/documents/${document.id}`);
    const notice = await screen.findByTestId("paper-no-oa");
    expect(notice).toHaveTextContent(ko.papers.noOpenAccessNotice);
    expect(screen.getByText(ko.papers.closedAccess)).toBeInTheDocument();
    await userEvent.upload(screen.getByLabelText(ko.papers.uploadInput), file("my.pdf", 20));
    await waitFor(() => expect(api.calls.some((c) => c.method === "uploadFiles")).toBe(true));
    // 올린 PDF 는 새 자료로 열린다
    await waitFor(() => expect(api.documents.some((d) => d.original_name === "my.pdf")).toBe(true));
  });

  it("shows paper.not_found as a clear failure", async () => {
    const api = makeFake();
    const { document } = await api.addPaper("https://example.org/notfound");
    renderApp(api, `/documents/${document.id}`);
    expect(await screen.findByTestId("status-note")).toHaveTextContent(ko.errors.paper.not_found);
    expect(screen.getByTestId("status-note")).toHaveAttribute("role", "alert");
  });
});
