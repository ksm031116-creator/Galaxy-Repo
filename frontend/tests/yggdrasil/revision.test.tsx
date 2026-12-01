import "./slow";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../../src/locales/ko/common.json";
import { parseFencedCode } from "../../src/components/code-body";
import { file, makeFake, renderApp } from "../helpers";

function seedCode() {
  const api = makeFake();
  const d = api.seedDocument({ title: "tool.py", original_name: "tool.py", size_bytes: 100, body_markdown: "```python\nimport os\n\nprint('hi')\n```" });
  api.seedDocument({ title: "other.py", original_name: "other.py", size_bytes: 55 });
  return { api, d };
}

async function upload(f: File) {
  await userEvent.upload(await screen.findByTestId("revision-input"), f);
}

describe("new revision upload (FR103)", () => {
  it("uploads a changed file as the next version: same document, one more commit, processing shown", async () => {
    const { api, d } = seedCode();
    renderApp(api, `/documents/${d.id}`);
    expect(await screen.findByRole("button", { name: ko.yggdrasil.revision.button })).toBeInTheDocument();
    await upload(file("tool.py", 120, "text/x-python"));
    await waitFor(() => expect(api.calls.some((c) => c.method === "uploadRevision" && c.args[0] === d.id)).toBe(true));
    expect(await screen.findByTestId("revision-outcome")).toHaveTextContent(ko.yggdrasil.revision.done);
    expect(await screen.findByTestId("status-note")).toHaveTextContent(ko.doc.processingNote);
    expect((await api.listDocuments()).total).toBe(2);
    expect((await api.getYggLog({ document_id: d.id })).items).toHaveLength(2);
  });

  it("explains 409 revision.unchanged", async () => {
    const { api, d } = seedCode();
    renderApp(api, `/documents/${d.id}`);
    await upload(file("tool.py", 100));
    expect(await screen.findByTestId("revision-outcome")).toHaveTextContent(ko.yggdrasil.revision.unchanged);
    expect((await api.getYggLog({ document_id: d.id })).items).toHaveLength(1);
  });

  it("explains 409 document.duplicate", async () => {
    const { api, d } = seedCode();
    renderApp(api, `/documents/${d.id}`);
    await upload(file("other.py", 55));
    expect(await screen.findByTestId("revision-outcome")).toHaveTextContent(ko.yggdrasil.revision.duplicate);
  });

  it("explains 413 upload.too_large", async () => {
    const { api, d } = seedCode();
    renderApp(api, `/documents/${d.id}`);
    await upload(file("huge.py", 201 * 1024 * 1024));
    expect(await screen.findByTestId("revision-outcome")).toHaveTextContent(ko.yggdrasil.revision.tooLarge);
  });

  it("links the versions panel to this document's branch in Yggdrasil Diff", async () => {
    const { api, d } = seedCode();
    renderApp(api, `/documents/${d.id}`);
    await userEvent.click(await screen.findByRole("tab", { name: ko.versions.tab }));
    const link = await screen.findByRole("link", { name: ko.yggdrasil.branchLink });
    expect(link).toHaveAttribute("href", `/yggdrasil?doc=${d.id}`);
  });
});

describe("code documents (FR104)", () => {
  it("renders a fenced-code body in monospace with line numbers", async () => {
    const { api, d } = seedCode();
    renderApp(api, `/documents/${d.id}`);
    const body = await screen.findByTestId("code-body");
    expect(body).toHaveAttribute("data-lang", "python");
    const lines = body.querySelectorAll(".line");
    expect(lines).toHaveLength(3);
    expect([...lines].map((l) => l.querySelector(".no")?.textContent)).toEqual(["1", "2", "3"]);
    expect(lines[2]).toHaveTextContent("print('hi')");
    expect(within(body).getByText("python")).toBeInTheDocument();
  });

  it("keeps ordinary documents as Markdown", async () => {
    const api = makeFake();
    const d = api.seedDocument({ title: "Prose", body_markdown: "# Heading\n\ntext" });
    renderApp(api, `/documents/${d.id}`);
    expect(await screen.findByRole("heading", { level: 1, name: "Heading" })).toBeInTheDocument();
    expect(screen.queryByTestId("code-body")).not.toBeInTheDocument();
  });

  it("parseFencedCode only accepts a body that is one code block", () => {
    expect(parseFencedCode("```js\na\n```")).toEqual({ lang: "js", code: "a" });
    expect(parseFencedCode("text\n```js\na\n```")).toBeNull();
    expect(parseFencedCode("```js\na\n```\nmore")).toBeNull();
    expect(parseFencedCode("```\na\n```\n\n```\nb\n```")).toBeNull();
  });

  it("the home drop zone says code files are accepted", async () => {
    const api = makeFake();
    renderApp(api, "/");
    expect(await screen.findByText(ko.home.drop.formats)).toBeInTheDocument();
    expect(ko.home.drop.formats).toContain("코드");
  });
});
