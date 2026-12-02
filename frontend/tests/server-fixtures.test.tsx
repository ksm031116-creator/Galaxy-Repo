// 진짜 서버가 남긴 응답(tests/fixtures/server/*.json, backend/tests/integration/test_contract_fixtures.py 가 만든다)을
// 진짜 클라이언트(httpApi)와 주요 화면에 그대로 먹이는 시험. 서버나 화면 한쪽만 바뀌면 여기서 걸린다.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { GalaxyPage } from "../src/galaxy";
import ko from "../src/locales/ko/common.json";
import { App } from "../src/app/App";
import { ApiError } from "../src/shared/api/client";
import { ERROR_CODES, errorKey, errorMessage } from "../src/shared/api/errors";
import { httpApi } from "../src/shared/api/http";
import type {
  AuditEntry,
  Category,
  ChangeSet,
  DocumentDetail,
  DocumentSummary,
  Job,
  PaperInfo,
  SearchResult,
  SessionResponse,
  StatusResponse,
  UploadResult,
  Version,
  VersionSnapshot,
} from "../src/shared/api/types";
import i18n from "../src/shared/i18n";

// ---- 저장된 응답 읽기 ----
const raw = import.meta.glob("./fixtures/server/*.json", { eager: true, import: "default" }) as Record<string, unknown>;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const fx = (name: string): any => {
  const value = raw[`./fixtures/server/${name}.json`];
  if (value === undefined) throw new Error(`fixture ${name} is missing (scripts/test.sh record-fixtures)`);
  return value;
};
type Entry = { method: string; path: string; status: number };
const index: Record<string, Entry> = { ...(fx("_index") as Record<string, Entry>), ...(fx("_index_accounts") as Record<string, Entry>) };

/** 버전 번호는 시험 순서에 따라 달라서 한 칸으로 본다 */
const norm = (path: string) => path.replace(/\/versions\/\d+/, "/versions/N");

interface Route {
  status: number;
  body: unknown;
}

/** 이름으로 고른 저장 응답을 (메서드, 경로) 로 내주는 가짜 fetch. 모르는 요청은 기록해 두었다가 시험이 확인한다. */
function serve(names: string[], extra: Record<string, Route> = {}) {
  const routes = new Map<string, Route>(Object.entries(extra));
  for (const n of names) {
    const e = index[n];
    if (!e) throw new Error(`no index entry for ${n}`);
    routes.set(`${e.method} ${norm(e.path.split("?")[0])}`, { status: e.status, body: raw[`./fixtures/server/${n}.json`] });
  }
  const calls: string[] = [];
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      const key = `${(init?.method ?? "GET").toUpperCase()} ${norm(url.pathname)}`;
      calls.push(key);
      urls.push(`${key}${url.search}`);
      const route = routes.get(key);
      if (!route) return new Response(JSON.stringify({ error: { code: "request.not_found", detail: {} } }), { status: 404 });
      return new Response(route.status === 204 ? null : JSON.stringify(route.body), { status: route.status, headers: { "content-type": "application/json" } });
    }),
  );
  return { calls, urls, unknown: () => [...new Set(calls.filter((c) => !routes.has(c)))] };
}

afterEach(() => vi.unstubAllGlobals());

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = (() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});

// ---- 모양 점검: 서버가 내는 키가 화면의 형식(types.ts)과 같은가 ----
function check<T>(label: string, value: unknown, required: readonly (keyof T)[], optional: readonly (keyof T)[] = []) {
  const keys = Object.keys(value as object);
  const allowed = new Set<string>([...required, ...optional].map(String));
  expect(
    keys.filter((k) => !allowed.has(k)),
    `${label}: 서버가 내는데 화면 형식에 없는 항목`,
  ).toEqual([]);
  expect(
    required.map(String).filter((k) => !keys.includes(k)),
    `${label}: 화면 형식에는 있는데 서버가 안 주는 항목`,
  ).toEqual([]);
}
/** 형식의 키가 하나라도 목록에서 빠지면 컴파일이 실패한다 */
type Covers<T, R extends keyof T, O extends keyof T = never> = Exclude<keyof T, R | O> extends never ? true : never;

const SUMMARY = ["id", "kind", "title", "original_name", "mime", "size_bytes", "status", "status_detail", "summary", "keywords", "partial_summary", "category", "uploaded_by", "created_at", "updated_at", "deleted_at"] as const;
const DETAIL_ONLY = ["body_markdown", "source_url", "category_reason", "category_by", "locks", "row_version", "has_original", "converter", "quality_note", "category_root"] as const;
const DETAIL_OPTIONAL = ["paper", "restore_notes", "restore_detail"] as const;
const _detailCovers: Covers<DocumentDetail, (typeof SUMMARY)[number] | (typeof DETAIL_ONLY)[number], (typeof DETAIL_OPTIONAL)[number]> = true;
const CATEGORY = ["id", "parent_id", "name", "description", "depth", "color_index", "document_count", "is_new", "is_uncategorized"] as const;
const _categoryCovers: Covers<Category, (typeof CATEGORY)[number]> = true;
const VERSION = ["version_no", "at", "changed_by", "fields", "change_set_id"] as const;
const _versionCovers: Covers<Version, (typeof VERSION)[number]> = true;
const CHANGE_SET = ["id", "kind", "at", "actor", "summary", "item_count", "reverted_at"] as const;
const _csCovers: Covers<ChangeSet, (typeof CHANGE_SET)[number]> = true;
const AUDIT = ["id", "at", "actor", "action", "target", "detail"] as const;
const _auditCovers: Covers<AuditEntry, (typeof AUDIT)[number]> = true;
const SEARCH = ["document", "score", "excerpt", "excerpt_from", "heading_path"] as const;
const _searchCovers: Covers<SearchResult, (typeof SEARCH)[number]> = true;
const PAPER = ["title", "authors", "year", "venue", "doi", "arxiv_id", "landing_url", "pdf_url", "open_access", "license"] as const;
const _paperCovers: Covers<PaperInfo, (typeof PAPER)[number]> = true;
const UPLOAD = ["file_name", "result", "document", "error_code"] as const;
const _uploadCovers: Covers<UploadResult, (typeof UPLOAD)[number]> = true;
const JOB = ["id", "kind", "status", "error_code", "result"] as const;
const _jobCovers: Covers<Job, (typeof JOB)[number]> = true;
const STATUS = ["ai", "queue", "documents"] as const;
const _statusCovers: Covers<StatusResponse, (typeof STATUS)[number]> = true;
const SESSION = ["mode", "setup_required", "user"] as const;
const _sessionCovers: Covers<SessionResponse, (typeof SESSION)[number], "setup_owner_login_id"> = true;
const SNAPSHOT_REQUIRED = ["title", "summary", "keywords", "category"] as const;
const SNAPSHOT_OPTIONAL = ["body_markdown", "category_id", "category_reason", "locks"] as const;
const _snapCovers: Covers<VersionSnapshot, (typeof SNAPSHOT_REQUIRED)[number], (typeof SNAPSHOT_OPTIONAL)[number]> = true;
void [_detailCovers, _categoryCovers, _versionCovers, _csCovers, _auditCovers, _searchCovers, _paperCovers, _uploadCovers, _jobCovers, _statusCovers, _sessionCovers, _snapCovers];

const summaryCheck = (label: string, v: unknown, extra: readonly string[] = []) =>
  check<DocumentSummary & Record<string, unknown>>(label, v, [...SUMMARY, ...extra] as never);
const detailCheck = (label: string, v: unknown) =>
  check<DocumentDetail>(label, v, [...SUMMARY, ...DETAIL_ONLY], DETAIL_OPTIONAL);

describe("server responses match the client types", () => {
  it("documents: list, detail, search, trash, related", async () => {
    serve(["documents", "document", "search", "trash", "paper_document", "document_patched"]);
    const list = await httpApi.listDocuments();
    check("DocumentList", list, ["items", "next_cursor", "total"]);
    list.items.forEach((d) => summaryCheck("DocumentSummary", d));
    detailCheck("DocumentDetail", await httpApi.getDocument(1));
    detailCheck("DocumentDetail(patched)", fx("document_patched"));
    const paperDoc = fx("paper_document") as DocumentDetail;
    detailCheck("DocumentDetail(paper)", paperDoc);
    check<PaperInfo>("PaperInfo", paperDoc.paper, PAPER);
    expect(paperDoc.has_original).toBe(true);
    const found = await httpApi.search("먼지 폭풍");
    check("SearchResponse", found, ["query", "semantic_available", "results"]);
    found.results.forEach((r) => {
      check<SearchResult>("SearchResult", r, SEARCH);
      summaryCheck("SearchResult.document", r.document);
    });
    const trash = await httpApi.listTrash();
    trash.items.forEach((d) => summaryCheck("TrashItem", d, ["purge_at"]));
  });

  it("versions, restore notes, trash restore detail, change sets, audit", async () => {
    serve(["versions", "version", "version_restore_notes", "trash_restore_moved", "change_sets", "audit"]);
    (await httpApi.listVersions(1)).items.forEach((v) => check<Version>("Version", v, VERSION));
    const one = await httpApi.getVersion(1, 1);
    expect(index.version.path).toMatch(/\/api\/documents\/1\/versions\/\d+$/);
    check("VersionDetail", one, ["version", "snapshot"]);
    check<VersionSnapshot>("VersionSnapshot", one.snapshot, SNAPSHOT_REQUIRED, SNAPSHOT_OPTIONAL);
    const restored = await httpApi.restoreVersion(1, 1);
    expect(restored.restore_notes).toEqual(["version.category_missing"]);
    const moved = fx("trash_restore_moved") as DocumentDetail;
    expect(moved.restore_detail).toMatchObject({ category_changed: true, reason: "ancestor" }); // 제빵이 없어져 상위 요리로
    check("RestoreDetail", moved.restore_detail, ["category_changed", "reason", "original_category_id"]);
    (await httpApi.listChangeSets()).items.forEach((c) => check<ChangeSet>("ChangeSet", c, CHANGE_SET));
    (await httpApi.listAudit()).items.forEach((e) => check<AuditEntry>("AuditEntry", e, AUDIT));
  });

  it("categories, galaxy, status, jobs, uploads, session, accounts", async () => {
    serve(["categories", "galaxy", "galaxy_pending", "status", "status_no_token", "job_answer", "job_reanalyze", "session", "accounts_session_setup", "accounts_session_member", "accounts_after_approve"]);
    (await httpApi.listCategories()).items.forEach((c) => check<Category>("Category", c, CATEGORY));
    for (const name of ["galaxy", "galaxy_pending", "galaxy_relayout"]) {
      const g = fx(name);
      check(`Galaxy(${name})`, g, ["layout_version", "categories", "stars"]);
      // radius·total_document_count(FR118)는 이 기록 뒤에 생긴 칸이다. 기록에 없으면 화면이 계산해 채운다(core/drill normalizeGalaxy).
      g.categories.forEach((c: unknown) => check(`GalaxyCategory(${name})`, c, ["id", "parent_id", "name", "color_index", "center", "document_count"], ["radius", "total_document_count"]));
      // born_at(FR119 타임랩스)은 주지 않던 기록도 있어 선택 칸이다. 없으면 화면이 created_at 을 쓴다.
      g.stars.forEach((s: unknown) => check(`GalaxyStar(${name})`, s, ["document_id", "title", "category_id", "position", "pending", "status", "created_at"], ["born_at"]));
    }
    // 처리 중 별은 분류된 별에서 아주 먼 고리(반지름 약 1000)에 놓인다
    const pending = fx("galaxy_pending").stars.filter((s: { pending: boolean }) => s.pending);
    expect(pending.length).toBeGreaterThan(0);
    for (const s of pending) expect(Math.hypot(s.position[0], s.position[2])).toBeGreaterThan(900);
    expect(fx("galaxy_pending").layout_version).toBe(1);
    expect(fx("galaxy_relayout").layout_version).toBeGreaterThan(1);
    check<StatusResponse>("Status", await httpApi.getStatus(), STATUS);
    expect(fx("status_no_token").ai).toEqual({ available: false, reason: "ai.no_token" });
    check<Job>("Job", await httpApi.getJob(fx("job_answer").id), JOB);
    check<Job>("Job(reanalyze)", fx("job_reanalyze"), JOB);
    const setup = await httpApi.getSession();
    check<SessionResponse>("Session", setup, SESSION);
    check("Session(setup)", fx("accounts_session_setup"), SESSION, ["setup_owner_login_id"] as never);
    expect(fx("accounts_session_setup").setup_owner_login_id).toBe("owner");
    check("Session(member)", fx("accounts_session_member"), SESSION);
    (fx("accounts_after_approve").items as unknown[]).forEach((a) => check("Account", a, ["id", "login_id", "role", "status", "created_at"]));
    ["upload_mars", "upload_rejected", "upload_duplicate"].forEach((n) => {
      check("UploadResponse", fx(n), ["items"]);
      fx(n).items.forEach((u: unknown) => check<UploadResult>(`UploadResult(${n})`, u, UPLOAD));
    });
    expect(fx("upload_rejected").items[0]).toMatchObject({ result: "rejected", error_code: "upload.empty", document: null });
  });

  it("builds the request URLs the server understands", async () => {
    const seen = serve(["documents_by_category", "documents_with_descendants", "audit_login", "documents_filtered"]);
    await httpApi.listDocuments({ category_id: 2, include_descendants: true });
    await httpApi.listDocuments({ status: "done", kind: "file" });
    await httpApi.listAudit({ login_id: "owner", action: "document.updated", actor: "user" });
    expect(seen.urls).toEqual([
      "GET /api/documents?category_id=2&include_descendants=true",
      "GET /api/documents?status=done&kind=file",
      "GET /api/audit?login_id=owner&action=document.updated&actor=user",
    ]);
    // 서버가 같은 이름의 검색어를 이해한다는 것은 저장된 요청 경로로 확인한다
    expect(index.documents_with_descendants.path).toContain("include_descendants=true");
    expect(index.audit_login.path).toContain("login_id=owner");
  });

  it("every error code the server answered with has a message", () => {
    const missing: string[] = [];
    for (const [name, entry] of Object.entries(index)) {
      if (entry.status < 400) continue;
      const code = (raw[`./fixtures/server/${name}.json`] as { error: { code: string } }).error.code;
      if (!ERROR_CODES.includes(code as never) || errorKey(code) === "errors.unknown") missing.push(`${name}: ${code}`);
      else expect(i18n.exists(errorKey(code)), code).toBe(true);
    }
    expect(missing).toEqual([]);
  });

  it("the owner sign-in delay shows how long to wait", async () => {
    serve(["accounts_error_locked"]);
    const err = await httpApi.login({ login_id: "owner", password: "x" }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).detail).toMatchObject({ retry_after_seconds: expect.any(Number) });
    expect(errorMessage((k, o) => i18n.t(k, o) as string, err)).toBe(ko.errors.auth.locked_wait.replace("{{seconds}}", String((err as ApiError).detail!.retry_after_seconds)));
  });
});

// ---- 화면 ----
function open(path: string) {
  return render(<App api={httpApi} initialPath={path} />);
}
const SHELL = ["session", "status"];

describe("screens render the recorded server responses", () => {
  it("home: recent documents, categories and the processing count", async () => {
    const seen = serve([...SHELL, "documents", "categories"]);
    open("/");
    const first = fx("documents").items[0] as DocumentSummary;
    expect((await screen.findAllByText(first.title)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(first.category!.name).length).toBeGreaterThan(0);
    expect(seen.unknown()).toEqual([]);
  });

  it("search: results with where the match is", async () => {
    const seen = serve([...SHELL, "search"]);
    open("/search?q=" + encodeURIComponent("먼지 폭풍"));
    const top = fx("search").results[0] as SearchResult;
    expect(await screen.findByText(top.document.title)).toBeInTheDocument();
    expect(await screen.findByText(ko.search.fromMeta)).toBeInTheDocument();
    expect(seen.unknown().filter((c) => c !== "GET /api/categories")).toEqual([]);
  });

  it("document: detail, versions tab without a body column for AI versions, and restore notes", async () => {
    const seen = serve([...SHELL, "document", "versions", "version", "related", "version_restore_notes"]);
    open("/documents/1");
    expect(await screen.findByRole("heading", { level: 1, name: (fx("document") as DocumentDetail).title })).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("tab", { name: ko.versions.tab }));
    const list = await screen.findByRole("list", { name: ko.versions.title });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(fx("versions").items.length);
    // 서버의 필드 이름(body_markdown)을 화면 문구로 바꿔 보여 준다
    expect(rows[0]).toHaveTextContent(ko.versions.field.body_markdown);
    expect(rows[0].textContent).not.toContain("body_markdown");
    // AI 가 남긴 버전(가장 오래된 것)에는 본문이 없어, 견줄 때 본문 줄이 "달라짐"으로 보이지 않는다
    await userEvent.click(within(rows[rows.length - 1]).getByRole("button", { name: /견주기|compare/i }));
    const cmp = await screen.findByTestId("version-compare");
    expect(cmp.querySelector('[data-field="body"]')).toBeNull();
    expect(seen.unknown()).toEqual([]);
  });

  it("document: the restore from a version shows the notice about the vanished category", async () => {
    serve([...SHELL, "document", "versions", "version", "related", "version_restore_notes"]);
    open("/documents/1");
    await userEvent.click(await screen.findByRole("tab", { name: ko.versions.tab }));
    const list = await screen.findByRole("list", { name: ko.versions.title });
    const rows = within(list).getAllByRole("listitem");
    await userEvent.click(within(rows[0]).getByRole("button", { name: /되돌리기/ }));
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: ko.versions.restoreConfirm }));
    expect(await screen.findByText(ko.versions.notes.version_category_missing)).toBeInTheDocument();
  });

  it("paper: details block, and the no-open-access notice says an uploaded PDF becomes a new document", async () => {
    const paper = fx("paper_document") as DocumentDetail;
    const closed = fx("paper_no_open_access") as DocumentDetail;
    serve([...SHELL, "paper_document", "paper_no_open_access", "related", "versions"]);
    open(`/documents/${paper.id}`);
    expect(await screen.findByTestId("paper-block")).toHaveTextContent(paper.paper!.title);
    render(<App api={httpApi} initialPath={`/documents/${closed.id}`} />);
    const notices = await screen.findAllByTestId("paper-no-oa");
    expect(notices[0]).toHaveTextContent(ko.papers.noOpenAccessNotice);
    expect(ko.papers.noOpenAccessNotice).toContain("새 자료");
    expect(closed.status_detail).toBe("paper.no_open_access");
    expect(closed.has_original).toBe(false);
  });

  it("categories: the tree from the flat list", async () => {
    serve([...SHELL, "categories", "documents_by_category"]);
    open("/categories");
    const cats = fx("categories").items as Category[];
    expect(await screen.findByText(cats.find((c) => !c.is_uncategorized)!.name)).toBeInTheDocument();
  });

  it("galaxy: the recorded payload reaches the list view of the real galaxy api", async () => {
    serve(["galaxy"]);
    render(<GalaxyPage />);
    const g = fx("galaxy");
    expect(await screen.findByText(g.stars[0].title, { exact: true })).toBeInTheDocument();
  });

  it("history: every recorded action reads as a sentence, never as a raw code", async () => {
    serve([...SHELL, "audit"]);
    open("/history");
    const entries = fx("audit").items as AuditEntry[];
    await screen.findByRole("list", { name: ko.audit.listLabel });
    const text = screen.getByRole("list", { name: ko.audit.listLabel }).textContent ?? "";
    for (const a of new Set(entries.map((e) => e.action))) {
      expect(text, a).not.toContain(a);
      expect(i18n.exists(`audit.actions.${a.replace(".", "_")}`), a).toBe(true);
    }
  });

  it("trash: items with the purge date", async () => {
    serve([...SHELL, "trash"]);
    open("/trash");
    const items = fx("trash").items as { title: string }[];
    expect((await screen.findAllByText(items[0].title)).length).toBeGreaterThan(0);
  });

  it("team: accounts and statuses of the owner view", async () => {
    const seen = serve(["accounts_session_owner", "status", "accounts_after_approve", "backups"], {
      // 아직 서버에 없는 쪽(다른 작업): 계약 문서의 예시 모양
      "GET /api/admin/settings": { status: 200, body: { member_ai_enabled: true, member_daily_tokens: 150000, team_daily_tokens: 400000, per_request_tokens: 40000 } },
      "GET /api/usage": { status: 200, body: { me: { used_today: 0, limit_per_day: null, remaining: null, unlimited: true }, team: { used_today: 0, limit_per_day: 400000 }, by_account: [] } },
    });
    open("/team");
    expect(await screen.findByText("kim")).toBeInTheDocument();
    expect((await screen.findAllByText(ko.team.status.approved)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(ko.team.role.member).length).toBeGreaterThan(0);
    expect(seen.unknown()).toEqual([]);
  });

  it("change sets: the summary code is shown as a sentence", async () => {
    serve([...SHELL, "change_sets"]);
    open("/changes");
    await screen.findByRole("list", { name: ko.changes.listLabel });
    const list = screen.getByRole("list", { name: ko.changes.listLabel });
    expect(list).toHaveTextContent(ko.changes.summary.document_analyzed);
    expect(list.textContent).not.toContain("document.analyzed");
    await waitFor(() => expect(within(list).getAllByText(ko.changes.kind.analyze).length).toBeGreaterThan(0));
  });
});
