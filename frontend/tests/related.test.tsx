import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

describe("related documents", () => {
  it("lists related documents with links, a similarity bar and text", async () => {
    const api = makeFake();
    const cat = api.addCategory({ name: "마케팅" });
    const a = api.seedDocument({ title: "브랜드 사례 A", category_id: cat.id, keywords: ["브랜드"] });
    const b = api.seedDocument({ title: "브랜드 사례 B", category_id: cat.id, keywords: ["브랜드"] });
    api.seedDocument({ title: "무관한 글", keywords: ["우주"] });
    renderApp(api, `/documents/${a.id}`);
    const block = await screen.findByTestId("related");
    const link = await within(block).findByRole("link", { name: "브랜드 사례 B" });
    expect(link).toHaveAttribute("href", `/documents/${b.id}`);
    expect(within(block).queryByText("무관한 글")).not.toBeInTheDocument();
    expect(within(block).getByRole("progressbar", { name: ko.related.similarity })).toHaveAttribute("aria-valuenow", "50");
    expect(block).toHaveTextContent(ko.related.percent.replace("{{value}}", "50"));
  });

  it("is symmetric: B lists A as well", async () => {
    const api = makeFake();
    const cat = api.addCategory({ name: "마케팅" });
    const a = api.seedDocument({ title: "사례 A", category_id: cat.id, keywords: ["브랜드"] });
    const b = api.seedDocument({ title: "사례 B", category_id: cat.id, keywords: ["브랜드"] });
    renderApp(api, `/documents/${b.id}`);
    expect(await within(await screen.findByTestId("related")).findByRole("link", { name: "사례 A" })).toHaveAttribute("href", `/documents/${a.id}`);
  });

  it("shows an empty state when nothing is similar", async () => {
    const api = makeFake();
    const a = api.seedDocument({ title: "외톨이", keywords: ["혼자"] });
    renderApp(api, `/documents/${a.id}`);
    expect(await within(await screen.findByTestId("related")).findByText(ko.related.empty)).toBeInTheDocument();
  });
});
