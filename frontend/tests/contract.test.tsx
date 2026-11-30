import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ko from "../src/locales/ko/common.json";
import { httpApi } from "../src/shared/api/http";
import { renderApp, makeFake } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

function stubFetch(body: unknown = {}) {
  const fn = vi.fn(async () => Response.json(body));
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("contract alignment (순서 2 보충)", () => {
  it("sends include_descendants and login_id as query values", async () => {
    const fn = stubFetch({ items: [], next_cursor: null, total: 0 });
    await httpApi.listDocuments({ category_id: 3, include_descendants: true });
    await httpApi.listAudit({ actor: "ai", login_id: "kim" });
    const urls = fn.mock.calls.map((c) => String((c as unknown[])[0]));
    expect(urls[0]).toBe("/api/documents?category_id=3&include_descendants=true");
    expect(urls[1]).toBe("/api/audit?actor=ai&login_id=kim");
  });

  it("the fake filters the audit log by login_id and by actor kind separately", async () => {
    const api = makeFake();
    api.logAudit("document.created", null, { kind: "user", login_id: "kim" });
    api.logAudit("document.analyzed", null, { kind: "ai", login_id: "kim", on_behalf_of: "kim" });
    api.logAudit("document.created", null, { kind: "user", login_id: "lee" });
    expect((await api.listAudit({ login_id: "kim" })).items).toHaveLength(2);
    expect((await api.listAudit({ actor: "ai" })).items).toHaveLength(1);
    expect((await api.listAudit({ actor: "user", login_id: "kim" })).items).toHaveLength(1);
  });

  it("answers 401 auth.required in accounts mode when nobody is logged in, except for session and login", async () => {
    const api = makeFake({ session: { mode: "accounts", setup_required: false, user: null } });
    await expect(api.listDocuments()).rejects.toMatchObject({ status: 401, code: "auth.required" });
    await expect(api.getSession()).resolves.toMatchObject({ user: null });
  });

  it("switches to the login screen by itself when a request gets 401, without a reload", async () => {
    const api = makeFake({ session: { mode: "accounts", setup_required: false, user: { id: 1, login_id: "kim", role: "member" } } });
    renderApp(api);
    expect(await screen.findByRole("navigation", { name: ko.nav.label })).toBeInTheDocument();
    // 서버 쪽에서 로그인이 풀린 것처럼 만든다. 상태 확인(주기적 요청)이 401 을 받는다.
    api.options.session.user = null;
    expect(await screen.findByRole("heading", { name: ko.signin.login.title })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: ko.nav.label })).not.toBeInTheDocument();
  });
});
