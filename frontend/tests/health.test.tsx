import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchHealth } from "../src/shared/api/health";

afterEach(() => vi.unstubAllGlobals());

function stubFetch(response: Response | Error) {
  const fn = vi.fn(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("health api client", () => {
  it("sends the custom header and reports ok", async () => {
    const fn = stubFetch(Response.json({ status: "ok", database: "up" }));
    expect(await fetchHealth()).toBe("ok");
    const [path, init] = fn.mock.calls[0] as unknown as [string, RequestInit];
    expect(path).toBe("/api/health");
    expect(new Headers(init.headers).get("X-Requested-With")).toBe("galaxy-archive");
  });

  it("reports degraded on 503", async () => {
    stubFetch(Response.json({ status: "degraded" }, { status: 503 }));
    expect(await fetchHealth()).toBe("degraded");
  });

  it("reports unreachable on network failure or a guard rejection", async () => {
    stubFetch(new TypeError("network"));
    expect(await fetchHealth()).toBe("unreachable");
    stubFetch(Response.json({ error: { code: "request.bad_host" } }, { status: 403 }));
    expect(await fetchHealth()).toBe("unreachable");
  });
});
