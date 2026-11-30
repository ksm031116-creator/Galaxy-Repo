import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../src/shared/api/client";
import { httpApi } from "../src/shared/api/http";
import { ERROR_CODES, codeOf, errorKey } from "../src/shared/api/errors";
import ko from "../src/locales/ko/common.json";
import en from "../src/locales/en/common.json";

afterEach(() => vi.unstubAllGlobals());

function stub(response: Response) {
  const fn = vi.fn(async () => response);
  vi.stubGlobal("fetch", fn);
  return fn;
}
type Call = [string, RequestInit];

describe("http api client (contract)", () => {
  it("sends the required header on every request", async () => {
    const fn = stub(Response.json({ items: [], next_cursor: null, total: 0 }));
    await httpApi.listDocuments({ category_id: 3, limit: 10 });
    const [path, init] = fn.mock.calls[0] as unknown as Call;
    expect(path).toBe("/api/documents?category_id=3&limit=10");
    expect(new Headers(init.headers).get("X-Requested-With")).toBe("galaxy-archive");
  });

  it("uploads files as multipart with the field name `files`", async () => {
    const fn = stub(Response.json({ items: [] }));
    await httpApi.uploadFiles([new File(["a"], "a.pdf"), new File(["b"], "b.md")]);
    const [path, init] = fn.mock.calls[0] as unknown as Call;
    expect(path).toBe("/api/documents/files");
    expect(init.method).toBe("POST");
    expect((init.body as FormData).getAll("files")).toHaveLength(2);
  });

  it("posts json for url, memo, answers and patches with row_version", async () => {
    const fn = stub(Response.json({ job_id: 1, document: {} }));
    await httpApi.addUrl("https://a.example/x");
    await httpApi.addMemo({ text: "hi" });
    await httpApi.requestAnswer("질문");
    await httpApi.updateDocument(5, { row_version: 4, title: "t" });
    const calls = fn.mock.calls as unknown as Call[];
    expect(calls.map((c) => [c[0], c[1].method])).toEqual([
      ["/api/documents/url", "POST"],
      ["/api/documents/memo", "POST"],
      ["/api/answers", "POST"],
      ["/api/documents/5", "PATCH"],
    ]);
    expect(JSON.parse(calls[3][1].body as string)).toEqual({ row_version: 4, title: "t" });
    expect(new Headers(calls[0][1].headers).get("Content-Type")).toBe("application/json");
  });

  it("returns undefined for 204 (delete)", async () => {
    stub(new Response(null, { status: 204 }));
    await expect(httpApi.deleteDocument(1)).resolves.toBeUndefined();
  });

  it("reads the contract error shape with code and detail", async () => {
    stub(Response.json({ error: { code: "document.conflict", detail: { current: { id: 1 } } } }, { status: 409 }));
    const err = await httpApi.updateDocument(1, { row_version: 1 }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(409);
    expect(err.code).toBe("document.conflict");
    expect(err.detail).toEqual({ current: { id: 1 } });
  });

  it("falls back to a code from the HTTP status when the body has none", () => {
    expect(codeOf(new ApiError(503, null))).toBe("ai.unavailable");
    expect(codeOf(new ApiError(413, null))).toBe("upload.too_large");
    expect(codeOf(new TypeError("x"))).toBeNull();
  });
});

describe("error code map", () => {
  const get = (obj: unknown, path: string) => path.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], obj);

  it("has a Korean and English message for every known code", () => {
    for (const code of ERROR_CODES) {
      expect(typeof get(ko, errorKey(code)), `ko ${code}`).toBe("string");
      expect(typeof get(en, errorKey(code)), `en ${code}`).toBe("string");
    }
  });

  it("sends unknown codes to the generic message", () => {
    expect(errorKey("something.new")).toBe("errors.unknown");
    expect(errorKey(null)).toBe("errors.unknown");
  });
});
