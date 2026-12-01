import { afterEach, describe, expect, it, vi } from "vitest";
import { httpApi } from "../../src/shared/api/http";
import { ERROR_CODES, errorKey } from "../../src/shared/api/errors";
import ko from "../../src/locales/ko/common.json";
import en from "../../src/locales/en/common.json";

afterEach(() => vi.unstubAllGlobals());

describe("real client: Yggdrasil Diff addresses and query names (API_CONTRACT)", () => {
  it.each([
    ["getYggTree", () => httpApi.getYggTree({ limit_per_document: 30, max_documents: 200 }), "GET", "/api/yggdrasil/tree?limit_per_document=30&max_documents=200"],
    ["getYggLog", () => httpApi.getYggLog({ document_id: 12, category_id: 3, actor: "ai", limit: 50, cursor: "50" }), "GET", "/api/yggdrasil/log?document_id=12&category_id=3&actor=ai&limit=50&cursor=50"],
    ["getYggDiff with from", () => httpApi.getYggDiff({ document_id: 12, to: "a1b2c3d", from: "e4f5a6b" }), "GET", "/api/yggdrasil/diff?document_id=12&to=a1b2c3d&from=e4f5a6b"],
    ["getYggDiff without from", () => httpApi.getYggDiff({ document_id: 12, to: "a1b2c3d" }), "GET", "/api/yggdrasil/diff?document_id=12&to=a1b2c3d"],
    ["getYggStorage", () => httpApi.getYggStorage(), "GET", "/api/yggdrasil/storage"],
    ["uploadRevision", () => httpApi.uploadRevision(12, new File(["x"], "a.py")), "POST", "/api/documents/12/revisions"],
  ])("%s", async (_name, call, method, path) => {
    const fn = vi.fn(async () => Response.json({}));
    vi.stubGlobal("fetch", fn);
    await call();
    const [url, init] = fn.mock.calls[0] as unknown as [string, RequestInit | undefined];
    expect(url).toBe(path);
    expect(init?.method ?? "GET").toBe(method);
  });

  it("sends the revision file as the form field `file` and returns the 200 DocumentDetail", async () => {
    const detail = { id: 12, title: "T" };
    const fn = vi.fn(async () => Response.json(detail, { status: 200 }));
    vi.stubGlobal("fetch", fn);
    const res = await httpApi.uploadRevision(12, new File(["x"], "a.py"));
    expect(res).toEqual(detail);
    const body = (fn.mock.calls[0] as unknown as [string, RequestInit])[1].body as FormData;
    expect(body.get("file")).toBeInstanceOf(File);
  });

  it("builds the original download address from the commit id", () => {
    expect(httpApi.revisionOriginalUrl(12, "a1b2c3d")).toBe("/api/documents/12/revisions/a1b2c3d/original");
  });
});

describe("Yggdrasil error codes have sentences in both languages", () => {
  it.each(["commit.not_found", "revision.unchanged", "revision.no_original", "document.duplicate", "upload.too_large"])("%s", (code) => {
    expect(ERROR_CODES).toContain(code);
    expect(errorKey(code)).toBe(`errors.${code}`);
    const [a, b] = code.split(".");
    for (const lang of [ko, en]) expect((lang.errors as unknown as Record<string, Record<string, string>>)[a][b]).toBeTruthy();
  });
});
