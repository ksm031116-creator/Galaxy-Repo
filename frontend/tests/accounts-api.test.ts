import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../src/shared/api/client";
import { FakeApi } from "../src/shared/api/fake";
import { httpApi } from "../src/shared/api/http";

afterEach(() => vi.unstubAllGlobals());

type Call = [string, RequestInit];
function stub(response: Response) {
  const fn = vi.fn(async () => response);
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("http api: accounts, audit and trash follow the contract", () => {
  it.each([
    ["setup", () => httpApi.setup({ setup_code: "c", password: "12345678" }), "POST", "/api/setup"],
    ["register", () => httpApi.register({ login_id: "kim", password: "12345678" }), "POST", "/api/auth/register"],
    ["login", () => httpApi.login({ login_id: "kim", password: "12345678" }), "POST", "/api/auth/login"],
    ["logout", () => httpApi.logout(), "POST", "/api/auth/logout"],
    ["approve", () => httpApi.approveAccount(2), "POST", "/api/admin/accounts/2/approve"],
    ["reject", () => httpApi.rejectAccount(2), "POST", "/api/admin/accounts/2/reject"],
    ["restore", () => httpApi.restoreTrash(5), "POST", "/api/trash/5/restore"],
    ["purge", () => httpApi.purgeTrash(5), "DELETE", "/api/trash/5"],
    ["delete category", () => httpApi.deleteCategory(5), "DELETE", "/api/categories/5"],
  ])("%s uses %s %s with the required header", async (_n, call, method, path) => {
    const fn = stub(new Response(null, { status: 204 }));
    await call();
    const [p, init] = fn.mock.calls[0] as unknown as Call;
    expect(p).toBe(path);
    expect(init.method).toBe(method);
    expect(new Headers(init.headers).get("X-Requested-With")).toBe("galaxy-archive");
  });

  it("builds the audit query from the filters", async () => {
    const fn = stub(Response.json({ items: [], next_cursor: null }));
    await httpApi.listAudit({ actor: "ai", action: "document.analyzed", document_id: 3, limit: 20, cursor: "40" });
    const [p] = fn.mock.calls[0] as unknown as Call;
    expect(p).toBe("/api/audit?actor=ai&action=document.analyzed&document_id=3&limit=20&cursor=40");
  });

  it("turns an error body into an ApiError with the code", async () => {
    stub(Response.json({ error: { code: "auth.locked" } }, { status: 401 }));
    await expect(httpApi.login({ login_id: "a", password: "b" })).rejects.toMatchObject({ status: 401, code: "auth.locked" });
  });
});

describe("fake api: accounts", () => {
  const accountsMode = (setup = false) =>
    new FakeApi({ session: { mode: "accounts", setup_required: setup, user: null } });

  it("setup checks the code first, then the password length, then creates the owner", async () => {
    const api = accountsMode(true);
    await expect(api.setup({ setup_code: "wrong", password: "12345678" })).rejects.toMatchObject({ status: 400, code: "setup.bad_code" });
    await expect(api.setup({ setup_code: "SETUP-CODE", password: "1234567" })).rejects.toMatchObject({ code: "password.too_short" });
    await api.setup({ setup_code: "SETUP-CODE", password: "12345678" });
    // 설정이 끝나면 서버가 바로 로그인시킨다
    const session = await api.getSession();
    expect(session.setup_required).toBe(false);
    expect(session.user).toMatchObject({ login_id: "owner", role: "owner" });
  });

  it("login reports each account state with its own code", async () => {
    const api = accountsMode();
    api.addAccount({ login_id: "wait", password: "pw-12345", status: "pending" });
    api.addAccount({ login_id: "no", password: "pw-12345", status: "rejected" });
    api.addAccount({ login_id: "lock", password: "pw-12345", status: "suspended" });
    api.addAccount({ login_id: "ok", password: "pw-12345" });
    const code = async (id: string, pw = "pw-12345") => api.login({ login_id: id, password: pw }).catch((e: ApiError) => e.code);
    expect(await code("ghost")).toBe("auth.bad_credentials");
    expect(await code("ok", "bad")).toBe("auth.bad_credentials");
    expect(await code("wait")).toBe("auth.pending");
    expect(await code("no")).toBe("auth.rejected");
    expect(await code("lock")).toBe("auth.locked");
    expect(await code("ok")).toBeUndefined();
  });

  it("locks an account after repeated wrong passwords", async () => {
    const api = accountsMode();
    api.addAccount({ login_id: "ok", password: "pw-12345" });
    for (let i = 0; i < 5; i++) await api.login({ login_id: "ok", password: "bad" }).catch(() => undefined);
    await expect(api.login({ login_id: "ok", password: "pw-12345" })).rejects.toMatchObject({ code: "auth.locked" });
  });

  it("register rejects a taken id, throttles, and leaves the request pending", async () => {
    const api = accountsMode();
    api.addAccount({ login_id: "taken" });
    await expect(api.register({ login_id: "taken", password: "12345678" })).rejects.toMatchObject({ status: 409, code: "auth.id_taken" });
    await api.register({ login_id: "kim", password: "12345678" });
    expect(api.accounts.find((a) => a.login_id === "kim")?.status).toBe("pending");
    for (let i = 0; i < 3; i++) await api.register({ login_id: `u${i}`, password: "12345678" });
    await expect(api.register({ login_id: "more", password: "12345678" })).rejects.toMatchObject({ status: 429, code: "auth.too_many_requests" });
  });

  it("only the owner may list and decide accounts; the list never contains passwords", async () => {
    const api = accountsMode();
    api.addAccount({ login_id: "owner", password: "pw-12345", role: "owner" });
    const kim = api.addAccount({ login_id: "kim", password: "pw-12345", role: "member", status: "approved" });
    await api.login({ login_id: "kim", password: "pw-12345" }).catch(() => undefined);
    await expect(api.listAccounts()).rejects.toMatchObject({ status: 403, code: "auth.forbidden" });
    await api.login({ login_id: "owner", password: "pw-12345" });
    const { items } = await api.listAccounts();
    expect(JSON.stringify(items)).not.toContain("pw-12345");
    await api.approveAccount(kim.id);
    expect(api.accounts.find((a) => a.id === kim.id)?.status).toBe("approved");
    await expect(api.rejectAccount(999)).rejects.toMatchObject({ status: 404, code: "account.not_found" });
  });
});

describe("fake api: audit and trash", () => {
  it("records its own actions, newest first, with the right actor kinds", async () => {
    const api = new FakeApi();
    const doc = api.seedDocument({ title: "자료" });
    await api.updateDocument(doc.id, { row_version: 1, title: "새 제목" });
    await api.deleteDocument(doc.id);
    await api.restoreTrash(doc.id);
    const { job_id } = await api.reanalyze(doc.id);
    await api.getJob(job_id);
    const { items } = await api.listAudit();
    expect(items.map((e) => e.action)).toEqual(["document.analyzed", "document.restored", "document.deleted", "document.updated"]);
    expect(items[0].actor).toMatchObject({ kind: "ai", on_behalf_of: "owner" });
    expect(items[1].actor).toMatchObject({ kind: "user", login_id: "owner" });
  });

  it("filters by actor kind, action and document, and pages with next_cursor", async () => {
    const api = new FakeApi();
    const a = api.seedDocument({ title: "a" });
    const b = api.seedDocument({ title: "b" });
    for (const d of [a, a, b]) await api.updateDocument(d.id, { row_version: d.row_version, title: "x" }).catch(() => undefined);
    api.logAudit("account.requested", { type: "account", id: 9, title: "kim" }, { kind: "system" });
    expect((await api.listAudit({ actor: "system" })).items).toHaveLength(1);
    expect((await api.listAudit({ document_id: b.id })).items.every((e) => e.target?.id === b.id)).toBe(true);
    const first = await api.listAudit({ limit: 2 });
    expect(first.items).toHaveLength(2);
    expect(first.next_cursor).not.toBeNull();
    const rest = await api.listAudit({ limit: 2, cursor: first.next_cursor! });
    expect(rest.items.map((e) => e.id)).not.toContain(first.items[0].id);
  });

  it("trash keeps purge dates, restores, and purges for the owner only", async () => {
    const api = new FakeApi();
    const d = api.seedDocument({ title: "지울 것" });
    await api.deleteDocument(d.id);
    const [item] = (await api.listTrash()).items;
    expect(item.id).toBe(d.id);
    expect(new Date(item.purge_at).getTime()).toBeGreaterThan(Date.now() + 29 * 86_400_000);
    await api.restoreTrash(d.id);
    expect((await api.listTrash()).items).toHaveLength(0);
    await expect(api.restoreTrash(d.id)).rejects.toMatchObject({ status: 404 });
    await api.deleteDocument(d.id);
    api.options.session.user = { id: 2, login_id: "kim", role: "member" };
    await expect(api.purgeTrash(d.id)).rejects.toMatchObject({ status: 403, code: "auth.forbidden" });
    api.options.session.user = { id: 1, login_id: "owner", role: "owner" };
    await api.purgeTrash(d.id);
    expect(api.documents).toHaveLength(0);
    expect((await api.listAudit()).items[0].action).toBe("document.purged");
  });
});
