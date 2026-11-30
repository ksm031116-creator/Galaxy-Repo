import { afterEach, describe, expect, it, vi } from "vitest";
import { httpApi } from "../src/shared/api/http";
import { ERROR_CODES } from "../src/shared/api/errors";
import { validateSettings } from "../src/shared/settings";
import ko from "../src/locales/ko/common.json";
import { FakeApi } from "../src/shared/api/fake";

afterEach(() => vi.unstubAllGlobals());

describe("real client: step 3 addresses", () => {
  it.each([
    ["listVersions", () => httpApi.listVersions(5), "GET", "/api/documents/5/versions"],
    ["getVersion", () => httpApi.getVersion(5, 2), "GET", "/api/documents/5/versions/2"],
    ["restoreVersion", () => httpApi.restoreVersion(5, 2), "POST", "/api/documents/5/versions/2/restore"],
    ["listChangeSets", () => httpApi.listChangeSets({ limit: 10 }), "GET", "/api/change-sets?limit=10"],
    ["revertChangeSet", () => httpApi.revertChangeSet(41), "POST", "/api/change-sets/41/revert"],
    ["getUsage", () => httpApi.getUsage(), "GET", "/api/usage"],
    ["getSettings", () => httpApi.getSettings(), "GET", "/api/admin/settings"],
    ["updateSettings", () => httpApi.updateSettings({ per_request_tokens: 1000 }), "PATCH", "/api/admin/settings"],
    ["addPaper", () => httpApi.addPaper("https://arxiv.org/abs/2401.00001"), "POST", "/api/papers"],
    ["listRelated", () => httpApi.listRelated(5, 3), "GET", "/api/documents/5/related?limit=3"],
    ["listBackups", () => httpApi.listBackups(), "GET", "/api/admin/backups"],
    ["createBackup", () => httpApi.createBackup(), "POST", "/api/admin/backups"],
  ])("%s", async (_name, call, method, path) => {
    const fn = vi.fn(async () => Response.json({}));
    vi.stubGlobal("fetch", fn);
    await call();
    const [url, init] = fn.mock.calls[0] as unknown as [string, RequestInit | undefined];
    expect(url).toBe(path);
    expect(init?.method ?? "GET").toBe(method);
    if (method !== "GET") expect(new Headers(init?.headers).get("X-Requested-With")).toBe("galaxy-archive");
  });

  it("sends the settings patch as JSON", async () => {
    const fn = vi.fn(async () => Response.json({}));
    vi.stubGlobal("fetch", fn);
    await httpApi.updateSettings({ member_ai_enabled: false });
    expect((fn.mock.calls[0] as unknown as [string, RequestInit])[1].body).toBe('{"member_ai_enabled":false}');
  });
});

describe("error codes of step 3 have messages", () => {
  it("every new code is known and has a Korean text", () => {
    for (const code of ["ai.quota_exceeded", "change_set.already_reverted", "paper.no_open_access", "paper.not_found", "version.not_found"]) {
      expect(ERROR_CODES).toContain(code);
      const [a, b] = code.split(".");
      expect((ko.errors as unknown as Record<string, Record<string, string>>)[a][b]).toBeTruthy();
    }
  });
});

describe("fake api: versions", () => {
  function setup() {
    const api = new FakeApi();
    const doc = api.seedDocument({ title: "원본 제목", keywords: ["a"] });
    return { api, doc };
  }

  it("records a version for each real change, newest first, and none for a lock-only change", async () => {
    const { api, doc } = setup();
    // 버전 N 은 N 번째 변경 "전"의 모습이라, 아직 바뀐 것이 없으면 버전도 없다(서버와 같다)
    expect((await api.listVersions(doc.id)).items).toEqual([]);
    const updated = await api.updateDocument(doc.id, { row_version: doc.row_version, title: "새 제목" });
    await api.updateDocument(doc.id, { row_version: updated.row_version, locks: { title: false } });
    const { items } = await api.listVersions(doc.id);
    expect(items.map((v) => v.version_no)).toEqual([1]);
    expect(items[0]).toMatchObject({ fields: ["title"], changed_by: { kind: "user", login_id: "owner" }, change_set_id: null });
  });

  it("returns the content of a version and 404 version.not_found for a missing one", async () => {
    const { api, doc } = setup();
    await api.updateDocument(doc.id, { row_version: doc.row_version, title: "새 제목" });
    expect((await api.getVersion(doc.id, 1)).snapshot.title).toBe("원본 제목");
    await expect(api.getVersion(doc.id, 9)).rejects.toMatchObject({ status: 404, code: "version.not_found" });
  });

  it("restores an old version as a new version and keeps the history", async () => {
    const { api, doc } = setup();
    await api.updateDocument(doc.id, { row_version: doc.row_version, title: "새 제목" });
    const restored = await api.restoreVersion(doc.id, 1);
    expect(restored.title).toBe("원본 제목");
    const { items } = await api.listVersions(doc.id);
    expect(items).toHaveLength(2);
    expect(items[0].fields).toEqual(["title"]);
    expect(restored.restore_notes).toEqual([]);
  });
});

describe("fake api: change sets", () => {
  it("lists a set with its item count, and reverting restores every document once", async () => {
    const api = new FakeApi();
    const a = api.seedDocument({ title: "가" });
    const b = api.seedDocument({ title: "나" });
    const cs = api.seedChangeSet("analyze", [a.id, b.id], (d) => {
      d.summary = "AI가 바꿈";
    });
    const list = await api.listChangeSets();
    expect(list.items[0]).toMatchObject({ id: cs.id, kind: "analyze", item_count: 2, reverted_at: null });
    expect((await api.getDocument(a.id)).summary).toBe("AI가 바꿈");
    expect((await api.listVersions(a.id)).items[0]).toMatchObject({ changed_by: { kind: "ai" }, change_set_id: cs.id });

    await api.revertChangeSet(cs.id);
    expect((await api.getDocument(a.id)).summary).toBe("가 요약");
    expect((await api.listChangeSets()).items[0].reverted_at).not.toBeNull();
    await expect(api.revertChangeSet(cs.id)).rejects.toMatchObject({ status: 409, code: "change_set.already_reverted" });
    await expect(api.revertChangeSet(999)).rejects.toMatchObject({ status: 404 });
  });
});

describe("fake api: usage and settings", () => {
  const member = () => new FakeApi({ session: { mode: "accounts", setup_required: false, user: { id: 2, login_id: "kim", role: "member" } } });
  const owner = () => new FakeApi({ session: { mode: "accounts", setup_required: false, user: { id: 1, login_id: "owner", role: "owner" } } });

  it("gives a member the remaining allowance and hides the team numbers", async () => {
    const api = member();
    api.setUsage("kim", 42_000);
    const u = await api.getUsage();
    expect(u.me).toEqual({ used_today: 42_000, limit_per_day: 150_000, remaining: 108_000, unlimited: false });
    expect(u.team).toBeNull();
    expect(u.by_account).toBeNull();
  });

  it("gives the owner unlimited use plus the team and per-account numbers", async () => {
    const api = owner();
    api.addAccount({ login_id: "owner", role: "owner" });
    api.addAccount({ login_id: "kim" });
    api.setUsage("kim", 42_000, 180_000);
    const u = await api.getUsage();
    expect(u.me).toMatchObject({ unlimited: true, limit_per_day: null, remaining: null });
    expect(u.team).toEqual({ used_today: 42_000, limit_per_day: 400_000 });
    expect(u.by_account?.find((x) => x.account.login_id === "kim")).toMatchObject({ used_today: 42_000, used_week: 180_000 });
  });

  it("answers 429 ai.quota_exceeded over the limit and 403 ai.member_disabled when AI is off for members", async () => {
    const api = member();
    api.setUsage("kim", 150_000);
    await expect(api.requestAnswer("질문")).rejects.toMatchObject({ status: 429, code: "ai.quota_exceeded" });
    api.setUsage("kim", 0);
    api.settings.member_ai_enabled = false;
    await expect(api.requestAnswer("질문")).rejects.toMatchObject({ status: 403, code: "ai.member_disabled" });
  });

  it("only the owner reads or changes settings; a patch merges and is validated", async () => {
    await expect(member().getSettings()).rejects.toMatchObject({ status: 403 });
    const api = owner();
    expect(await api.updateSettings({ per_request_tokens: 20_000 })).toMatchObject({ per_request_tokens: 20_000, member_daily_tokens: 150_000 });
    await expect(api.updateSettings({ per_request_tokens: 999_999 })).rejects.toMatchObject({ status: 400, code: "input.invalid" });
    expect((await api.getSettings()).per_request_tokens).toBe(20_000);
  });

  it("holds uploads of a member as waiting_ai with the reason code when the allowance is gone", async () => {
    const api = member();
    api.addAccount({ login_id: "kim", role: "member" });
    api.setUsage("kim", 150_000);
    const q = api.seedDocument({ title: "대기2", status: "indexing", uploaded_by: { id: 2, login_id: "kim" } });
    api.advance();
    expect(api.documents.find((x) => x.id === q.id)).toMatchObject({ status: "waiting_ai", status_detail: "ai.quota" });
  });
});

describe("settings validation", () => {
  const ok = { member_daily_tokens: 150000, team_daily_tokens: 400000, per_request_tokens: 40000 };
  it("accepts good values, including numbers typed as text", () => {
    expect(validateSettings(ok)).toEqual({});
    expect(validateSettings({ member_daily_tokens: "150000", team_daily_tokens: "400000", per_request_tokens: " 40000 " })).toEqual({});
  });
  it("rejects blanks, text, zero, negatives and decimals", () => {
    for (const bad of ["", "abc", "0", "-5", "1.5"]) {
      expect(validateSettings({ ...ok, per_request_tokens: bad }).per_request_tokens).toBeDefined();
    }
    expect(validateSettings({ ...ok, team_daily_tokens: "0" }).team_daily_tokens).toBe("tooSmall");
    expect(validateSettings({ ...ok, team_daily_tokens: "999999999" }).team_daily_tokens).toBe("tooLarge");
  });
  it("keeps per-request <= member daily <= team daily", () => {
    expect(validateSettings({ ...ok, per_request_tokens: 150001 }).per_request_tokens).toBe("perRequestOverMember");
    expect(validateSettings({ ...ok, member_daily_tokens: 400001 }).member_daily_tokens).toBe("memberOverTeam");
  });
});

describe("fake api: papers", () => {
  it("creates a paper document with the paper block", async () => {
    const api = new FakeApi();
    const { document } = await api.addPaper("https://arxiv.org/abs/2401.00001");
    expect(document.kind).toBe("paper");
    const detail = await api.getDocument(document.id);
    expect(detail.paper).toMatchObject({ arxiv_id: "2401.00001", open_access: true, pdf_url: "https://arxiv.org/pdf/2401.00001" });
    expect(detail.has_original).toBe(true);
  });

  it("without a free copy: finishes with paper.no_open_access and no original", async () => {
    const api = new FakeApi();
    const { document } = await api.addPaper("https://example.org/closed-paper");
    for (let i = 0; i < 5; i++) api.advance();
    const detail = await api.getDocument(document.id);
    expect(detail).toMatchObject({ status: "done", status_detail: "paper.no_open_access", has_original: false });
    expect(detail.paper?.open_access).toBe(false);
  });

  it("reports paper.not_found as a failed conversion and rejects bad or blocked addresses", async () => {
    const api = new FakeApi();
    const { document } = await api.addPaper("https://example.org/notfound");
    expect(document).toMatchObject({ status: "convert_failed", status_detail: "paper.not_found" });
    await expect(api.addPaper("nope")).rejects.toMatchObject({ status: 400, code: "url.invalid" });
    await expect(api.addPaper("http://localhost/x")).rejects.toMatchObject({ code: "url.blocked" });
  });
});

describe("fake api: related and backups", () => {
  it("relates documents symmetrically by shared keywords and category", async () => {
    const api = new FakeApi();
    const cat = api.addCategory({ name: "마케팅" });
    const a = api.seedDocument({ title: "A", category_id: cat.id, keywords: ["브랜드"] });
    const b = api.seedDocument({ title: "B", category_id: cat.id, keywords: ["브랜드"] });
    api.seedDocument({ title: "C", keywords: ["우주"] });
    const ra = await api.listRelated(a.id);
    const rb = await api.listRelated(b.id);
    expect(ra.items.map((r) => r.document.id)).toEqual([b.id]);
    expect(rb.items.map((r) => r.document.id)).toEqual([a.id]);
    expect(ra.items[0].score).toBeCloseTo(rb.items[0].score);
    expect((await api.listRelated(a.id, 0)).items).toHaveLength(0);
  });

  it("lets only the owner list and create backups; a created backup appears after the job is done", async () => {
    const m = new FakeApi({ session: { mode: "accounts", setup_required: false, user: { id: 2, login_id: "kim", role: "member" } } });
    await expect(m.listBackups()).rejects.toMatchObject({ status: 403 });
    await expect(m.createBackup()).rejects.toMatchObject({ status: 403 });
    const api = new FakeApi();
    expect((await api.listBackups()).items).toEqual([]);
    const { job_id } = await api.createBackup();
    expect((await api.getJob(job_id)).status).toBe("running");
    expect((await api.getJob(job_id)).status).toBe("done");
    expect((await api.getJob(job_id)).status).toBe("done");
    const { items } = await api.listBackups();
    expect(items).toHaveLength(1);
    expect(items[0].name).toMatch(/^backup-\d{8}-\d{4}\.tar\.gz$/);
  });
});
