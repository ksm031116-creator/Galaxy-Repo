import { ApiError } from "./client";
import { validateSettings } from "../settings";
import { bodyDiff, byteLength, languageOfName, shortHash, splitLines } from "./fakeYgg";
import type {
  AccountItem,
  AccountStatus,
  ActorKind,
  AnswerResult,
  Api,
  AuditEntry,
  AuditList,
  AuditQuery,
  AdminSettings,
  BackupItem,
  ChangeSet,
  ChangeSetKind,
  ChangeSetList,
  Commit,
  CommitAction,
  CommitField,
  Credentials,
  YggDiff,
  YggDiffQuery,
  YggLog,
  YggLogQuery,
  YggOverview,
  YggStorage,
  YggTree,
  YggTreeBranch,
  YggTreeQuery,
  PaperInfo,
  RelatedItem,
  UsageResponse,
  Version,
  VersionDetail,
  VersionSnapshot,
  TrashItem,
  Category,
  CategoryRef,
  DocumentDetail,
  DocumentKind,
  DocumentList,
  DocumentPatch,
  DocumentQuery,
  DocumentStatus,
  DocumentSummary,
  Job,
  SearchOptions,
  SearchResponse,
  SessionResponse,
  StatusResponse,
  UploadResult,
} from "./types";

const MAX_BYTES = 200 * 1024 * 1024;
const PROCESSING_ORDER: DocumentStatus[] = ["queued", "converting", "indexing", "analyzing", "done"];
const UNSUPPORTED_EXT = [".exe", ".zip", ".bin"];

export interface FakeOptions {
  /** 읽을 때마다 처리 중인 자료를 한 단계씩 진행시킨다(상태 갱신 시험용) */
  progressOnRead?: boolean;
  aiAvailable?: boolean;
  aiReason?: string | null;
  semanticAvailable?: boolean;
  session?: SessionResponse;
  /** 최초 설정에서 맞아야 하는 코드 */
  setupCode?: string;
}

interface FakeJob extends Job {
  question?: string;
  docId?: number;
  polls: number;
}

interface FakeAccount extends AccountItem {
  password: string;
}

interface VersionRecord {
  /** fields 는 목록을 읽을 때 계산한다 */
  version: Omit<Version, "fields">;
  /** 바뀌기 전의 모습(서버와 같다) */
  snapshot: VersionSnapshot;
}

interface FakeChangeSet extends ChangeSet {
  /** 되돌릴 때 쓰는 이전 모습(자료 번호 -> 바꾸기 전 내용) */
  before: Map<number, VersionSnapshot>;
}

export interface FakeUsage {
  today: number;
  week: number;
}

/** 변경(커밋) 하나와 그 변경 직후의 모습 */
interface FakeCommit {
  commit: Omit<Commit, "document_title" | "is_head" | "restore_version_no" | "document_language">;
  state: { title: string; summary: string | null; keywords: string[]; category: string[]; body: string };
  order: number;
  /** 이 변경에서 "원본"으로 보관한 파일 */
  original: { name: string; size: number } | null;
}

type Who = { kind: ActorKind; login_id: string | null };

/** 로그인 없이도 부를 수 있는 요청(health 는 Api 에 없다) */
const OPEN_METHODS = new Set(["getSession", "setup", "register", "login", "logout"]);

const TRASH_DAYS = 30;
const MAX_BAD_LOGINS = 5;
const MAX_REGISTERS = 5;
const MIN_PASSWORD = 8;

/**
 * 계약(docs/API_CONTRACT.md)을 그대로 따르는 메모리 속 가짜 서버.
 * 시험과 서버 없이 화면을 볼 때만 쓴다.
 */
export class FakeApi implements Api {
  documents: DocumentDetail[] = [];
  categories: Category[] = [];
  accounts: FakeAccount[] = [];
  /** 이 가짜 서버가 한 일의 기록(오래된 것부터 쌓고, 읽을 때 최근 것부터 돌려준다) */
  audit: AuditEntry[] = [];
  purgeAt = new Map<number, string>();
  /** 자료별 버전 기록(오래된 것부터) */
  versionLog = new Map<number, VersionRecord[]>();
  changeSets: FakeChangeSet[] = [];
  settings: AdminSettings = { member_ai_enabled: true, member_daily_tokens: 150_000, team_daily_tokens: 400_000, per_request_tokens: 40_000 };
  /** 로그인 아이디별 토큰 사용량(시험이 값을 넣는다) */
  usage: Record<string, FakeUsage> = {};
  backups: BackupItem[] = [];
  /** 자료별 변경(커밋) 기록(오래된 것부터). 시험이 직접 만지지 않고 서버 동작으로만 쌓인다 */
  commitLog = new Map<number, FakeCommit[]>();
  private commitOrder = 0;
  private deduplicated = 0;
  private docFingerprint = new Map<number, string>();
  private nextChangeSetId = 41;
  private nextAuditId = 500;
  private nextAccountId = 1;
  private badLogins = new Map<string, number>();
  private registerCount = 0;
  private jobs: FakeJob[] = [];
  private nextDocId = 1;
  private nextJobId = 100;
  private fingerprints = new Map<string, number>();
  options: Required<Omit<FakeOptions, "session">> & { session: SessionResponse };
  /** 시험이 호출 내용을 확인할 수 있게 남기는 기록 */
  calls: { method: string; args: unknown[] }[] = [];
  /** 다음 요청 하나를 실패시키고 싶을 때 */
  failNext: { method: keyof Api; error: ApiError } | null = null;

  constructor(options: FakeOptions = {}) {
    this.options = {
      progressOnRead: false,
      aiAvailable: true,
      aiReason: null,
      semanticAvailable: true,
      setupCode: "SETUP-CODE",
      session: { mode: "single_owner", setup_required: false, user: { id: 1, login_id: "owner", role: "owner" } },
      ...options,
    };
    this.options.session = structuredClone(this.options.session);
    this.categories.push({
      id: 1,
      parent_id: null,
      name: "미분류",
      description: null,
      depth: 1,
      color_index: 8,
      document_count: 0,
      is_new: false,
      is_uncategorized: true,
    });
  }

  // ---- 시험용 도우미 ----
  addCategory(c: Partial<Category> & { name: string }): Category {
    const id = this.categories.reduce((m, x) => Math.max(m, x.id), 0) + 1;
    const parent = c.parent_id ? this.categories.find((x) => x.id === c.parent_id) : undefined;
    const cat: Category = {
      id,
      parent_id: null,
      description: null,
      depth: parent ? parent.depth + 1 : 1,
      color_index: id % 10,
      document_count: 0,
      is_new: false,
      is_uncategorized: false,
      ...c,
    };
    this.categories.push(cat);
    return cat;
  }

  seedDocument(partial: Partial<DocumentDetail> & { title: string; category_id?: number }): DocumentDetail {
    const { category_id, ...rest } = partial;
    const id = this.nextDocId++;
    const now = new Date().toISOString();
    const doc: DocumentDetail = {
      id,
      kind: "file",
      original_name: `${partial.title}.pdf`,
      mime: "application/pdf",
      size_bytes: 1234,
      status: "done",
      status_detail: null,
      summary: `${partial.title} 요약`,
      keywords: [],
      partial_summary: false,
      category: this.refOf(category_id ?? 1),
      uploaded_by: { id: 1, login_id: "owner" },
      created_at: now,
      updated_at: now,
      deleted_at: null,
      body_markdown: `# ${partial.title}\n\n본문입니다.`,
      source_url: null,
      category_reason: null,
      category_by: "ai",
      locks: { title: false, summary: false, category: false },
      row_version: 1,
      has_original: true,
      converter: "pymupdf",
      quality_note: null,
      category_root: null,
      paper: null,
      ...rest,
    };
    this.documents.unshift(doc);
    this.pushCommit(doc, "created", { kind: "user", login_id: doc.uploaded_by?.login_id ?? "owner" }, [], null, doc.created_at);
    if (doc.original_name && doc.size_bytes !== null) this.docFingerprint.set(doc.id, `${doc.original_name}:${doc.size_bytes}`);
    return doc;
  }

  /** 처리 중인 자료를 모두 한 단계 진행시킨다 */
  advance(): void {
    for (const d of this.documents) this.step(d);
  }

  /** 시험이 서버 쪽에서 몰래 고친 것처럼 값을 바꾼다(충돌 시험용) */
  bumpServerSide(id: number, change: Partial<DocumentDetail>): void {
    const d = this.mustFind(id);
    Object.assign(d, change, { row_version: d.row_version + 1, updated_at: new Date().toISOString() });
  }

  addAccount(a: { login_id: string; password?: string; role?: "owner" | "member"; status?: AccountStatus; created_at?: string }): FakeAccount {
    const acc: FakeAccount = {
      id: this.nextAccountId++,
      login_id: a.login_id,
      password: a.password ?? "password-1",
      role: a.role ?? "member",
      status: a.status ?? "approved",
      created_at: a.created_at ?? new Date().toISOString(),
    };
    this.accounts.push(acc);
    return acc;
  }

  /** 변경 로그에 한 줄을 남긴다. 행위자를 안 주면 지금 로그인한 계정(사람)이다. */
  logAudit(
    action: string,
    target: AuditEntry["target"],
    actor?: { kind: ActorKind; login_id?: string | null; on_behalf_of?: string | null },
    at: string = new Date().toISOString(),
  ): AuditEntry {
    const who = this.options.session.user?.login_id ?? "owner";
    const entry: AuditEntry = {
      id: this.nextAuditId++,
      at,
      actor: actor ? { kind: actor.kind, login_id: actor.login_id ?? null, ...(actor.on_behalf_of ? { on_behalf_of: actor.on_behalf_of } : {}) } : { kind: "user", login_id: who },
      action,
      target,
      detail: {},
    };
    this.audit.push(entry);
    return entry;
  }

  private snapshotOf(d: DocumentDetail): VersionSnapshot {
    return structuredClone({ title: d.title, summary: d.summary, keywords: d.keywords, category: d.category, body_markdown: d.body_markdown });
  }

  /** 바뀌기 전의 모습을 새 버전으로 남긴다(서버와 같다: 버전 N = N 번째 변경 전의 모습) */
  private recordVersion(d: DocumentDetail, before: VersionSnapshot, by: Who, changeSetId: number | null, action: CommitAction = "edited", extraFields: CommitField[] = [], original: FakeCommit["original"] = null): void {
    const list = this.versionLog.get(d.id) ?? [];
    list.push({ version: { version_no: list.length + 1, at: new Date().toISOString(), changed_by: by, change_set_id: changeSetId }, snapshot: before });
    this.versionLog.set(d.id, list);
    const fields = [...this.changedFields(before, d), ...extraFields] as CommitField[];
    this.pushCommit(d, action, by, [...new Set(fields)], list.length, new Date().toISOString(), before.body_markdown ?? d.body_markdown, original);
  }

  /** 변경 하나를 기록한다. 번호는 앞 변경 번호와 그 시점의 모습에서 만든다(git 처럼) */
  private pushCommit(d: DocumentDetail, action: CommitAction, by: Who, fields: CommitField[], versionNo: number | null, at: string, beforeBody: string | null = null, original: FakeCommit["original"] = null): void {
    const list = this.commitLog.get(d.id) ?? [];
    const state = { title: d.title, summary: d.summary, keywords: [...d.keywords], category: d.category && d.category.id !== this.categories[0]?.id ? d.category.path.map((p) => p.name) : [], body: d.body_markdown };
    const prev = list[list.length - 1];
    const diff = bodyDiff(beforeBody ?? "", d.body_markdown);
    const bodyChanged = beforeBody === null || beforeBody !== d.body_markdown;
    const id = shortHash(`${prev?.commit.id ?? ""}|${list.length}|${JSON.stringify(state)}|${action}`);
    list.push({
      commit: {
        id,
        document_id: d.id,
        seq: list.length + 1,
        version_no: versionNo,
        at,
        recorded_at: null,
        note: null,
        actor: { kind: by.kind, login_id: by.login_id },
        action,
        fields: action === "created" ? [] : fields,
        added_lines: bodyChanged ? diff.added : 0,
        removed_lines: bodyChanged ? diff.removed : 0,
        has_original: action === "created" ? d.has_original : original !== null || (prev?.commit.has_original ?? false),
      },
      state,
      order: this.commitOrder++,
      original: action === "created" && d.original_name ? { name: d.original_name, size: d.size_bytes ?? 0 } : original,
    });
    this.commitLog.set(d.id, list);
  }

  /** 버전 하나의 바뀐 항목 = 그 버전의 모습과 그다음 모습(다음 버전 또는 지금)의 차이 */
  private versionView(d: DocumentDetail, list: VersionRecord[], i: number): Version {
    const next = list[i + 1]?.snapshot ?? this.snapshotOf(d);
    return { ...list[i].version, fields: this.changedFields(list[i].snapshot, next) };
  }

  private changedFields(before: VersionSnapshot, d: Pick<VersionSnapshot, "title" | "summary" | "keywords" | "category" | "body_markdown">): string[] {
    const out: string[] = [];
    if (before.title !== d.title) out.push("title");
    if (before.summary !== d.summary) out.push("summary");
    if (JSON.stringify(before.keywords) !== JSON.stringify(d.keywords)) out.push("keywords");
    if (before.category?.id !== d.category?.id) out.push("category");
    if (before.body_markdown !== undefined && d.body_markdown !== undefined && before.body_markdown !== d.body_markdown) out.push("body_markdown");
    return out;
  }

  private me(): Who {
    return { kind: "user", login_id: this.options.session.user?.login_id ?? "owner" };
  }

  private applySnapshot(d: DocumentDetail, s: VersionSnapshot): void {
    d.title = s.title;
    d.summary = s.summary;
    d.keywords = [...s.keywords];
    d.category = s.category ? this.refOf(s.category.id) : this.refOf(1);
    if (s.body_markdown !== undefined) d.body_markdown = s.body_markdown;
    d.row_version += 1;
    d.updated_at = new Date().toISOString();
  }

  /** 시험·시연용: AI 가 한 번에 여러 자료를 바꾼 것처럼 변경 묶음을 만든다 */
  seedChangeSet(kind: ChangeSetKind, docIds: number[], mutate: (d: DocumentDetail) => void, opts: { summary?: string; at?: string } = {}): ChangeSet {
    const id = this.nextChangeSetId++;
    const login = this.options.session.user?.login_id ?? "owner";
    const before = new Map<number, VersionSnapshot>();
    for (const docId of docIds) {
      const d = this.mustFind(docId);
      const snap = this.snapshotOf(d);
      before.set(docId, snap);
      mutate(d);
      d.row_version += 1;
      d.updated_at = new Date().toISOString();
      this.recordVersion(d, snap, { kind: "ai", login_id: login }, id, kind === "revert" ? "reverted" : "analyzed");
    }
    const cs: FakeChangeSet = {
      id,
      kind,
      at: opts.at ?? new Date().toISOString(),
      actor: { kind: "ai", login_id: login, on_behalf_of: login },
      summary: opts.summary ?? (kind === "category_review" ? "category.reviewed" : "document.analyzed"),
      item_count: docIds.length,
      reverted_at: null,
      before,
    };
    this.changeSets.push(cs);
    return this.publicChangeSet(cs);
  }

  private publicChangeSet(cs: FakeChangeSet): ChangeSet {
    const { before, ...pub } = cs;
    void before;
    return structuredClone(pub);
  }

  setUsage(loginId: string, today: number, week: number = today): void {
    this.usage[loginId] = { today, week };
  }

  /** 이 사용자의 AI 가 막혀 있다면 그 이유 코드 */
  private aiBlock(loginId: string | null | undefined): "ai.member_disabled" | "ai.quota" | null {
    const role = loginId ? this.accountRole(loginId) : null;
    if (role !== "member") return null;
    if (!this.settings.member_ai_enabled) return "ai.member_disabled";
    if ((this.usage[loginId!]?.today ?? 0) >= this.settings.member_daily_tokens) return "ai.quota";
    return null;
  }

  private accountRole(loginId: string): "owner" | "member" | null {
    const acc = this.accounts.find((a) => a.login_id === loginId);
    if (acc) return acc.role;
    const u = this.options.session.user;
    return u && u.login_id === loginId ? (u.role as "owner" | "member") : null;
  }

  private docTarget(d: { id: number; title: string }): AuditEntry["target"] {
    return { type: "document", id: d.id, title: d.title };
  }

  private requireOwner() {
    if (this.options.session.user?.role !== "owner") throw new ApiError(403, "auth.forbidden");
  }

  // ---- 내부 ----
  private record(method: string, ...args: unknown[]) {
    this.calls.push({ method, args });
    // 계정 모드에서 로그인이 없으면 로그인·세션·최초 설정을 뺀 모든 요청이 401 auth.required (계약 "계정에 대한 보충")
    if (this.options.session.mode === "accounts" && !this.options.session.user && !OPEN_METHODS.has(method)) {
      throw new ApiError(401, "auth.required");
    }
    if (this.failNext && this.failNext.method === method) {
      const e = this.failNext.error;
      this.failNext = null;
      throw e;
    }
  }

  private refOf(categoryId: number): CategoryRef {
    const byId = new Map(this.categories.map((c) => [c.id, c]));
    const cat = byId.get(categoryId) ?? this.categories[0];
    const path: { id: number; name: string }[] = [];
    for (let c: Category | undefined = cat; c; c = c.parent_id ? byId.get(c.parent_id) : undefined) {
      path.unshift({ id: c.id, name: c.name });
    }
    return { id: cat.id, name: cat.name, color_index: cat.color_index, path };
  }

  private step(d: DocumentDetail): void {
    if (d.deleted_at) return;
    if (d.status === "waiting_ai" && this.options.aiAvailable && !this.aiBlock(d.uploaded_by?.login_id)) d.status = "analyzing";
    const i = PROCESSING_ORDER.indexOf(d.status);
    if (i < 0 || d.status === "done") return;
    const next = PROCESSING_ORDER[i + 1];
    if (d.status === "queued" && d.original_name && UNSUPPORTED_EXT.some((e) => d.original_name!.toLowerCase().endsWith(e))) {
      d.status = "convert_failed";
      d.status_detail = "convert.unsupported";
    } else if (next === "done") {
      d.status = "done";
      d.summary = `${d.title} 요약`;
      // 무료 공개본이 없는 논문은 PDF 없이 정보만 저장되고, 이유 코드가 남는다
      d.status_detail = d.paper && !d.paper.open_access ? "paper.no_open_access" : null;
    } else if (next === "analyzing" && (!this.options.aiAvailable || this.aiBlock(d.uploaded_by?.login_id))) {
      d.status = "waiting_ai";
      d.status_detail = this.aiBlock(d.uploaded_by?.login_id) ?? this.options.aiReason ?? "ai.no_token";
    } else {
      d.status = next;
    }
    d.updated_at = new Date().toISOString();
  }

  private readTick() {
    if (this.options.progressOnRead) this.advance();
  }

  private mustFind(id: number): DocumentDetail {
    const d = this.documents.find((x) => x.id === id && !x.deleted_at);
    if (!d) throw new ApiError(404, "document.not_found");
    return d;
  }

  private summaryOf(d: DocumentDetail): DocumentSummary {
    const { body_markdown, source_url, category_reason, category_by, locks, row_version, has_original, converter, quality_note, category_root, paper, ...s } = d;
    void body_markdown; void source_url; void category_reason; void category_by; void locks; void row_version; void has_original; void converter; void quality_note; void category_root; void paper;
    return structuredClone(s);
  }

  private newDoc(kind: DocumentKind, title: string, extra: Partial<DocumentDetail> = {}): DocumentDetail {
    const d = this.seedDocument({
      title,
      kind,
      status: "queued",
      summary: null,
      category_by: null,
      category: this.refOf(1),
      has_original: kind === "file",
      converter: null,
      ...extra,
    });
    this.logAudit("document.created", this.docTarget(d));
    return d;
  }

  // ---- Api ----
  async getStatus(): Promise<StatusResponse> {
    this.record("getStatus");
    const live = this.documents.filter((d) => !d.deleted_at);
    const processing = live.filter((d) => ["queued", "converting", "indexing", "analyzing"].includes(d.status)).length;
    return {
      ai: { available: this.options.aiAvailable, reason: this.options.aiAvailable ? null : (this.options.aiReason ?? "ai.no_token") },
      queue: { ingest: processing, ai: live.filter((d) => d.status === "waiting_ai").length },
      documents: { total: live.length, processing, failed: live.filter((d) => d.status.endsWith("_failed")).length },
    };
  }

  async getSession(): Promise<SessionResponse> {
    this.record("getSession");
    return structuredClone(this.options.session);
  }

  async listDocuments(query: DocumentQuery = {}): Promise<DocumentList> {
    this.record("listDocuments", query);
    this.readTick();
    let items = this.documents.filter((d) => !d.deleted_at);
    if (query.category_id !== undefined) {
      const ids = query.include_descendants ? this.descendantIds(query.category_id) : new Set([query.category_id]);
      items = items.filter((d) => d.category !== null && ids.has(d.category.id));
    }
    if (query.status) items = items.filter((d) => d.status === query.status);
    if (query.kind) items = items.filter((d) => d.kind === query.kind);
    const limit = Math.min(query.limit ?? 50, 200);
    return { items: items.slice(0, limit).map((d) => this.summaryOf(d)), next_cursor: null, total: items.length };
  }

  private descendantIds(rootId: number): Set<number> {
    const ids = new Set([rootId]);
    for (let grew = true; grew; ) {
      grew = false;
      for (const c of this.categories) {
        if (c.parent_id !== null && ids.has(c.parent_id) && !ids.has(c.id)) {
          ids.add(c.id);
          grew = true;
        }
      }
    }
    return ids;
  }

  async getDocument(id: number): Promise<DocumentDetail> {
    this.record("getDocument", id);
    this.readTick();
    return structuredClone(this.mustFind(id));
  }

  async uploadFiles(files: File[]): Promise<{ items: UploadResult[] }> {
    this.record("uploadFiles", files.map((f) => f.name));
    const items: UploadResult[] = files.map((f) => {
      if (f.size === 0) return { file_name: f.name, result: "rejected", document: null, error_code: "upload.empty" };
      if (f.size > MAX_BYTES) return { file_name: f.name, result: "rejected", document: null, error_code: "upload.too_large" };
      const key = `${f.name}:${f.size}`;
      const existingId = this.fingerprints.get(key);
      const existing = existingId ? this.documents.find((d) => d.id === existingId) : undefined;
      if (existing) {
        return {
          file_name: f.name,
          result: existing.deleted_at ? "in_trash" : "duplicate",
          document: this.summaryOf(existing),
          error_code: null,
        };
      }
      const dot = f.name.lastIndexOf(".");
      const doc = this.newDoc("file", dot > 0 ? f.name.slice(0, dot) : f.name, { original_name: f.name, mime: f.type || null, size_bytes: f.size });
      this.fingerprints.set(key, doc.id);
      return { file_name: f.name, result: "created", document: this.summaryOf(doc), error_code: null };
    });
    return { items };
  }

  async addUrl(url: string): Promise<{ document: DocumentSummary }> {
    this.record("addUrl", url);
    let parsed: URL;
    try {
      parsed = new URL(url);
      if (!/^https?:$/.test(parsed.protocol)) throw new Error("scheme");
    } catch {
      throw new ApiError(400, "url.invalid");
    }
    if (["localhost", "127.0.0.1"].includes(parsed.hostname)) throw new ApiError(400, "url.blocked");
    const d = this.newDoc("url", parsed.hostname, { source_url: url, original_name: null, mime: null, size_bytes: null });
    return { document: this.summaryOf(d) };
  }

  async addMemo(input: { title?: string; text: string }): Promise<{ document: DocumentSummary }> {
    this.record("addMemo", input);
    if (!input.text.trim()) throw new ApiError(400, "memo.empty");
    const d = this.newDoc("memo", input.title?.trim() || input.text.trim().slice(0, 20), {
      body_markdown: input.text,
      original_name: null,
      mime: null,
      size_bytes: null,
    });
    return { document: this.summaryOf(d) };
  }

  async updateDocument(id: number, patch: DocumentPatch): Promise<DocumentDetail> {
    this.record("updateDocument", id, patch);
    const d = this.mustFind(id);
    if (patch.row_version !== d.row_version) {
      throw new ApiError(409, "document.conflict", { current: structuredClone(d) });
    }
    const before = this.snapshotOf(d);
    if (patch.title !== undefined) { d.title = patch.title; d.locks.title = true; }
    if (patch.summary !== undefined) { d.summary = patch.summary; d.locks.summary = true; }
    if (patch.keywords !== undefined) d.keywords = patch.keywords;
    if (patch.category_id !== undefined) {
      d.category = this.refOf(patch.category_id);
      d.locks.category = true;
      d.category_by = "user";
    }
    if (patch.body_markdown !== undefined) d.body_markdown = patch.body_markdown;
    if (patch.locks) Object.assign(d.locks, patch.locks);
    d.row_version += 1;
    d.updated_at = new Date().toISOString();
    if (this.changedFields(before, d).length > 0) this.recordVersion(d, before, this.me(), null, "edited");
    this.logAudit("document.updated", this.docTarget(d));
    return structuredClone(d);
  }

  async deleteDocument(id: number): Promise<void> {
    this.record("deleteDocument", id);
    const d = this.mustFind(id);
    const now = new Date();
    d.deleted_at = now.toISOString();
    this.purgeAt.set(id, new Date(now.getTime() + TRASH_DAYS * 86_400_000).toISOString());
    this.logAudit("document.deleted", this.docTarget(d));
  }

  private newJob(kind: string, extra: Partial<FakeJob> = {}): { job_id: number } {
    const job: FakeJob = { id: this.nextJobId++, kind, status: "queued", error_code: null, result: null, polls: 0, ...extra };
    this.jobs.push(job);
    return { job_id: job.id };
  }

  async reanalyze(id: number): Promise<{ job_id: number }> {
    this.record("reanalyze", id);
    const d = this.mustFind(id);
    d.status = this.options.aiAvailable ? "analyzing" : "waiting_ai";
    return this.newJob("analyze", { docId: id });
  }

  async retry(id: number): Promise<{ job_id: number }> {
    this.record("retry", id);
    const d = this.mustFind(id);
    d.status = "queued";
    d.status_detail = null;
    return this.newJob("convert");
  }

  originalUrl(id: number): string {
    return `/api/documents/${id}/original`;
  }

  async search(q: string, options: SearchOptions = {}): Promise<SearchResponse> {
    this.record("search", q, options);
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const results = this.documents
      .filter((d) => !d.deleted_at)
      .filter((d) => options.category_id === undefined || d.category?.id === options.category_id)
      .filter((d) => !options.kind || d.kind === options.kind)
      .flatMap((d) => {
        const body = d.body_markdown.toLowerCase();
        const meta = `${d.title} ${d.summary ?? ""}`.toLowerCase();
        const hit = words.find((w) => body.includes(w) || meta.includes(w));
        if (!hit) return [];
        const inBody = body.includes(hit);
        const idx = inBody ? body.indexOf(hit) : 0;
        const excerpt = inBody ? d.body_markdown.slice(Math.max(0, idx - 20), idx + 60) : (d.summary ?? d.title);
        return [{ document: this.summaryOf(d), score: 0.8, excerpt, excerpt_from: inBody ? ("body" as const) : ("meta" as const), heading_path: null }];
      })
      .slice(0, options.limit ?? 20);
    return { query: q, semantic_available: this.options.semanticAvailable, results };
  }

  async requestAnswer(question: string): Promise<{ job_id: number }> {
    this.record("requestAnswer", question);
    const block = this.aiBlock(this.options.session.user?.login_id);
    if (block === "ai.member_disabled") throw new ApiError(403, "ai.member_disabled");
    if (block === "ai.quota") throw new ApiError(429, "ai.quota_exceeded");
    if (!this.options.aiAvailable) throw new ApiError(503, "ai.unavailable");
    return this.newJob("answer", { question });
  }

  async getJob(id: number): Promise<Job> {
    this.record("getJob", id);
    const job = this.jobs.find((j) => j.id === id);
    if (!job) throw new ApiError(404, "job.not_found");
    job.polls += 1;
    if (job.kind === "answer") {
      if (job.polls === 1) job.status = "running";
      else if (job.polls >= 2) {
        job.status = "done";
        job.result = this.answerFor(job.question ?? "");
      }
    } else if (job.kind === "backup") {
      if (job.polls === 1) job.status = "running";
      else if (job.status !== "done") {
        job.status = "done";
        const now = new Date();
        const stamp = now.toISOString().replace(/[-:T]/g, "").slice(0, 12);
        this.backups.unshift({ name: `backup-${stamp.slice(0, 8)}-${stamp.slice(8)}.tar.gz`, size_bytes: 1_234_567, created_at: now.toISOString() });
      }
    } else {
      if (job.status !== "done" && job.kind === "analyze" && job.docId !== undefined) {
        const d = this.documents.find((x) => x.id === job.docId);
        // AI 가 한 일은 요청한 사람 이름과 함께 남는다(FR60)
        if (d) this.logAudit("document.analyzed", this.docTarget(d), { kind: "ai", login_id: this.options.session.user?.login_id ?? "owner", on_behalf_of: this.options.session.user?.login_id ?? "owner" });
      }
      job.status = "done";
    }
    const { question, polls, docId, ...pub } = job;
    void question; void polls; void docId;
    return structuredClone(pub);
  }

  private answerFor(question: string): AnswerResult {
    const words = question.toLowerCase().split(/\s+/).filter((w) => w.length > 1);
    const hits = this.documents.filter((d) => !d.deleted_at && words.some((w) => d.body_markdown.toLowerCase().includes(w) || d.title.toLowerCase().includes(w)));
    if (hits.length === 0) return { found: false, answer: "", citations: [] };
    return {
      found: true,
      answer: `보관된 자료 ${hits.length}건에서 답을 찾았습니다.`,
      citations: hits.slice(0, 3).map((d) => ({
        document_id: d.id,
        title: d.title,
        quote: d.body_markdown.replace(/^#.*\n+/, "").slice(0, 60),
        heading_path: null,
      })),
    };
  }

  async listCategories(): Promise<{ items: Category[] }> {
    this.record("listCategories");
    const items = this.categories.map((c) => ({
      ...c,
      document_count: this.documents.filter((d) => !d.deleted_at && d.category?.id === c.id).length,
    }));
    return { items };
  }

  async deleteCategory(id: number): Promise<void> {
    this.record("deleteCategory", id);
    this.requireOwner();
    const cat = this.categories.find((c) => c.id === id);
    if (!cat) throw new ApiError(404, "category.not_found");
    if (cat.is_uncategorized) throw new ApiError(409, "category.protected");
    const ids = new Set([id]);
    for (let grew = true; grew; ) {
      grew = false;
      for (const c of this.categories) if (c.parent_id !== null && ids.has(c.parent_id) && !ids.has(c.id)) grew = !!ids.add(c.id);
    }
    const count = this.documents.filter((d) => !d.deleted_at && d.category && ids.has(d.category.id)).length;
    if (count > 0) throw new ApiError(409, "category.not_empty", { document_count: count });
    this.categories = this.categories.filter((c) => !ids.has(c.id));
    this.logAudit("category.deleted", { type: "category", id, title: cat.name });
  }

  // ---- 계정 ----
  async setup(input: { setup_code: string; password: string }): Promise<void> {
    this.record("setup", input);
    if (!this.options.session.setup_required) throw new ApiError(400, "setup.bad_code");
    if (input.setup_code !== this.options.setupCode) throw new ApiError(400, "setup.bad_code");
    if (input.password.length < MIN_PASSWORD) throw new ApiError(400, "password.too_short");
    // 설정이 끝나면 서버가 바로 로그인시킨다(계약)
    const loginId = this.options.session.setup_owner_login_id ?? "owner";
    const owner = this.addAccount({ login_id: loginId, password: input.password, role: "owner", status: "approved" });
    this.options.session.setup_required = false;
    delete this.options.session.setup_owner_login_id;
    this.options.session.user = { id: owner.id, login_id: owner.login_id, role: owner.role };
  }

  async register(input: Credentials): Promise<void> {
    this.record("register", input);
    if (this.registerCount >= MAX_REGISTERS) throw new ApiError(429, "auth.too_many_requests");
    this.registerCount += 1;
    if (this.accounts.some((a) => a.login_id === input.login_id)) throw new ApiError(409, "auth.id_taken");
    const acc = this.addAccount({ login_id: input.login_id, password: input.password, role: "member", status: "pending" });
    this.logAudit("account.requested", { type: "account", id: acc.id, title: acc.login_id }, { kind: "system", login_id: null });
  }

  async login(input: Credentials): Promise<void> {
    this.record("login", input);
    const acc = this.accounts.find((a) => a.login_id === input.login_id);
    if (!acc) throw new ApiError(401, "auth.bad_credentials");
    if (acc.status === "suspended") throw new ApiError(401, "auth.locked");
    if (acc.password !== input.password) {
      const n = (this.badLogins.get(acc.login_id) ?? 0) + 1;
      this.badLogins.set(acc.login_id, n);
      if (n >= MAX_BAD_LOGINS) acc.status = "suspended";
      throw new ApiError(401, "auth.bad_credentials");
    }
    if (acc.status === "pending") throw new ApiError(401, "auth.pending");
    if (acc.status === "rejected") throw new ApiError(401, "auth.rejected");
    this.badLogins.delete(acc.login_id);
    this.options.session.user = { id: acc.id, login_id: acc.login_id, role: acc.role };
  }

  async logout(): Promise<void> {
    this.record("logout");
    this.options.session.user = null;
  }

  async listAccounts(): Promise<{ items: AccountItem[] }> {
    this.record("listAccounts");
    this.requireOwner();
    return { items: this.accounts.map(({ password, ...a }) => { void password; return { ...a }; }) };
  }

  private decide(id: number, to: "approved" | "rejected"): void {
    this.requireOwner();
    const acc = this.accounts.find((a) => a.id === id);
    if (!acc) throw new ApiError(404, "account.not_found");
    acc.status = to;
    this.logAudit(to === "approved" ? "account.approved" : "account.rejected", { type: "account", id: acc.id, title: acc.login_id });
  }

  async approveAccount(id: number): Promise<void> {
    this.record("approveAccount", id);
    this.decide(id, "approved");
  }

  async rejectAccount(id: number): Promise<void> {
    this.record("rejectAccount", id);
    this.decide(id, "rejected");
  }

  // ---- 변경 로그와 휴지통 ----
  async listAudit(query: AuditQuery = {}): Promise<AuditList> {
    this.record("listAudit", query);
    let rows = [...this.audit].sort((a, b) => b.at.localeCompare(a.at) || b.id - a.id);
    if (query.actor) rows = rows.filter((r) => r.actor.kind === query.actor);
    if (query.login_id) rows = rows.filter((r) => r.actor.login_id === query.login_id);
    if (query.action) rows = rows.filter((r) => r.action === query.action);
    if (query.document_id !== undefined) rows = rows.filter((r) => r.target?.type === "document" && r.target.id === query.document_id);
    const start = query.cursor ? Number(query.cursor) : 0;
    const limit = Math.min(query.limit ?? 50, 200);
    const end = start + limit;
    return { items: structuredClone(rows.slice(start, end)), next_cursor: end < rows.length ? String(end) : null };
  }

  async listTrash(): Promise<{ items: TrashItem[] }> {
    this.record("listTrash");
    const items = this.documents
      .filter((d) => d.deleted_at)
      .sort((a, b) => b.deleted_at!.localeCompare(a.deleted_at!))
      .map((d) => ({ ...this.summaryOf(d), purge_at: this.purgeAt.get(d.id) ?? d.deleted_at! }));
    return { items };
  }

  private mustFindInTrash(id: number): DocumentDetail {
    const d = this.documents.find((x) => x.id === id && x.deleted_at);
    if (!d) throw new ApiError(404, "document.not_found");
    return d;
  }

  async restoreTrash(id: number): Promise<DocumentDetail> {
    this.record("restoreTrash", id);
    const d = this.mustFindInTrash(id);
    d.deleted_at = null;
    this.purgeAt.delete(id);
    this.logAudit("document.restored", this.docTarget(d));
    // 카테고리가 지워졌으면 서버처럼 가장 가까운 살아 있는 위 카테고리, 없으면 미분류로 간다
    const original = d.category?.id ?? null;
    if (d.category && !this.categories.some((c) => c.id === original)) {
      const alive = d.category.path.slice(0, -1).reverse().find((p) => this.categories.some((c) => c.id === p.id));
      d.category = this.refOf(alive?.id ?? this.categories[0].id);
      const reason = alive ? "ancestor" : "uncategorized";
      return { ...structuredClone(d), restore_detail: { category_changed: true, reason, original_category_id: original } };
    }
    return { ...structuredClone(d), restore_detail: { category_changed: false, reason: null, original_category_id: null } };
  }

  async purgeTrash(id: number): Promise<void> {
    this.record("purgeTrash", id);
    this.requireOwner();
    const d = this.mustFindInTrash(id);
    this.documents = this.documents.filter((x) => x.id !== id);
    this.purgeAt.delete(id);
    this.logAudit("document.purged", this.docTarget(d));
  }

  // ---- 순서 3: 버전과 AI 작업 되돌리기 ----
  async listVersions(id: number): Promise<{ items: Version[] }> {
    this.record("listVersions", id);
    this.mustFind(id);
    const d = this.mustFind(id);
    const list = this.versionLog.get(id) ?? [];
    return { items: structuredClone(list.map((_, i) => this.versionView(d, list, i)).reverse()) };
  }

  async getVersion(id: number, versionNo: number): Promise<VersionDetail> {
    this.record("getVersion", id, versionNo);
    const d = this.mustFind(id);
    const list = this.versionLog.get(id) ?? [];
    const i = list.findIndex((r) => r.version.version_no === versionNo);
    if (i < 0) throw new ApiError(404, "version.not_found");
    return structuredClone({ version: this.versionView(d, list, i), snapshot: list[i].snapshot });
  }

  async restoreVersion(id: number, versionNo: number): Promise<DocumentDetail> {
    this.record("restoreVersion", id, versionNo);
    const d = this.mustFind(id);
    const rec = this.versionLog.get(id)?.find((r) => r.version.version_no === versionNo);
    if (!rec) throw new ApiError(404, "version.not_found");
    const before = this.snapshotOf(d);
    this.applySnapshot(d, rec.snapshot);
    if (this.changedFields(before, d).length > 0) this.recordVersion(d, before, this.me(), null, "restored");
    this.logAudit("document.version_restored", this.docTarget(d));
    return { ...structuredClone(d), restore_notes: [] };
  }

  async listChangeSets(query: { limit?: number; cursor?: string } = {}): Promise<ChangeSetList> {
    this.record("listChangeSets", query);
    const rows = [...this.changeSets].sort((a, b) => b.at.localeCompare(a.at) || b.id - a.id);
    const start = query.cursor ? Number(query.cursor) : 0;
    const end = start + Math.min(query.limit ?? 50, 200);
    return { items: rows.slice(start, end).map((c) => this.publicChangeSet(c)), next_cursor: end < rows.length ? String(end) : null };
  }

  async revertChangeSet(id: number): Promise<void> {
    this.record("revertChangeSet", id);
    const cs = this.changeSets.find((c) => c.id === id);
    if (!cs) throw new ApiError(404, "change_set.not_found");
    if (cs.reverted_at) throw new ApiError(409, "change_set.already_reverted");
    for (const [docId, snap] of cs.before) {
      const d = this.documents.find((x) => x.id === docId && !x.deleted_at);
      if (!d) continue;
      const before = this.snapshotOf(d);
      this.applySnapshot(d, snap);
      this.recordVersion(d, before, this.me(), null, "reverted");
    }
    cs.reverted_at = new Date().toISOString();
    this.logAudit("change_set.reverted", null);
  }

  // ---- 순서 3: 토큰 한도와 사용량 ----
  async getUsage(): Promise<UsageResponse> {
    this.record("getUsage");
    const user = this.options.session.user;
    const login = user?.login_id ?? "owner";
    const used = this.usage[login]?.today ?? 0;
    if (!user || user.role === "owner") {
      const people = this.accounts.length > 0 ? this.accounts.filter((a) => a.status === "approved") : [{ id: user?.id ?? 1, login_id: login, role: "owner" as const }];
      return {
        me: { used_today: used, limit_per_day: null, remaining: null, unlimited: true },
        team: { used_today: Object.values(this.usage).reduce((n, u) => n + u.today, 0), limit_per_day: this.settings.team_daily_tokens },
        by_account: people.map((a) => ({ account: { id: a.id, login_id: a.login_id, role: a.role }, used_today: this.usage[a.login_id]?.today ?? 0, used_week: this.usage[a.login_id]?.week ?? 0 })),
      };
    }
    const limit = this.settings.member_daily_tokens;
    return { me: { used_today: used, limit_per_day: limit, remaining: Math.max(0, limit - used), unlimited: false }, team: null, by_account: null };
  }

  async getSettings(): Promise<AdminSettings> {
    this.record("getSettings");
    this.requireOwner();
    return { ...this.settings };
  }

  async updateSettings(patch: Partial<AdminSettings>): Promise<AdminSettings> {
    this.record("updateSettings", patch);
    this.requireOwner();
    const next = { ...this.settings, ...patch };
    if (Object.keys(validateSettings(next)).length > 0 || typeof next.member_ai_enabled !== "boolean") throw new ApiError(400, "input.invalid");
    this.settings = next;
    this.logAudit("settings.changed", { type: "settings", id: null, title: null });
    return { ...this.settings };
  }

  // ---- 순서 3: 논문 ----
  async addPaper(url: string): Promise<{ document: DocumentSummary }> {
    this.record("addPaper", url);
    let parsed: URL;
    try {
      parsed = new URL(url);
      if (!/^https?:$/.test(parsed.protocol)) throw new Error("scheme");
    } catch {
      throw new ApiError(400, "url.invalid");
    }
    if (["localhost", "127.0.0.1"].includes(parsed.hostname)) throw new ApiError(400, "url.blocked");
    // 시험·시연용 약속: 주소에 notfound 가 있으면 논문 정보를 못 찾고, closed 가 있으면 무료 공개본이 없다
    if (/notfound/i.test(url)) {
      const d = this.newDoc("paper", parsed.hostname, { source_url: url, original_name: null, mime: null, size_bytes: null, has_original: false, status: "convert_failed", status_detail: "paper.not_found" });
      return { document: this.summaryOf(d) };
    }
    const arxiv = /arxiv\.org\/(?:abs|pdf)\/([\w.]+)/.exec(url)?.[1] ?? null;
    const openAccess = !/closed/i.test(url);
    const paper: PaperInfo = {
      title: arxiv ? `Paper ${arxiv}` : `Paper from ${parsed.hostname}`,
      authors: ["Kim", "Lee"],
      year: 2024,
      venue: arxiv ? "arXiv" : parsed.hostname,
      doi: arxiv ? `10.48550/arXiv.${arxiv}` : null,
      arxiv_id: arxiv,
      landing_url: url,
      pdf_url: openAccess ? (arxiv ? `https://arxiv.org/pdf/${arxiv}` : `${url}.pdf`) : null,
      open_access: openAccess,
      license: openAccess ? "CC BY 4.0" : null,
    };
    const d = this.newDoc("paper", paper.title, {
      source_url: url,
      paper,
      has_original: openAccess,
      original_name: openAccess ? `${arxiv ?? "paper"}.pdf` : null,
      mime: openAccess ? "application/pdf" : null,
      size_bytes: null,
    });
    return { document: this.summaryOf(d) };
  }

  // ---- 순서 3: 관련 자료 ----
  async listRelated(id: number, limit = 5): Promise<{ items: RelatedItem[] }> {
    this.record("listRelated", id, limit);
    const base = this.mustFind(id);
    const items = this.documents
      .filter((d) => !d.deleted_at && d.id !== base.id)
      .map((d) => {
        const shared = d.keywords.filter((k) => base.keywords.includes(k)).length;
        const sameCategory = d.category !== null && d.category.id === base.category?.id && !base.category?.name.includes("미분류");
        // 양쪽에서 같은 값이 나오는 대칭 점수(계약: A 의 관련 자료에 B 가 있으면 B 에도 A 가 있다)
        return { document: this.summaryOf(d), score: Math.min(0.95, (sameCategory ? 0.3 : 0) + shared * 0.2) };
      })
      .filter((r) => r.score >= 0.3)
      .sort((a, b) => b.score - a.score || b.document.id - a.document.id)
      .slice(0, limit);
    return { items };
  }

  // ---- 순서 3: 백업 ----
  async listBackups(): Promise<{ items: BackupItem[] }> {
    this.record("listBackups");
    this.requireOwner();
    return { items: structuredClone(this.backups) };
  }

  async createBackup(): Promise<{ job_id: number }> {
    this.record("createBackup");
    this.requireOwner();
    return this.newJob("backup");
  }

  // ---- Yggdrasil Diff ----
  private commitView(d: DocumentDetail, c: FakeCommit): Commit {
    const list = this.commitLog.get(d.id) ?? [];
    const i = list.indexOf(c);
    // 이 변경 직후의 모습 = 다음 변경 직전의 버전(서버 규칙). HEAD 는 지금 모습 그대로라 null
    const next = list[i + 1];
    return structuredClone({
      ...c.commit,
      document_title: d.title,
      is_head: i === list.length - 1,
      restore_version_no: next ? next.commit.version_no : null,
      document_language: languageOfName(this.originalAt(list, i)?.name),
    });
  }

  /** 그 변경 시점에 보관 중인 원본 파일(그 변경이나 그 앞에서 가장 최근에 올린 것) */
  private originalAt(list: FakeCommit[], i: number): FakeCommit["original"] {
    for (let k = i; k >= 0; k--) if (list[k].original) return list[k].original;
    return null;
  }

  /** 첫 화면(카테고리 나무): 카테고리마다 아래까지 합친 자료 수와 변경 수(휴지통 제외) */
  async getYggOverview(): Promise<YggOverview> {
    this.record("getYggOverview");
    const live = this.documents.filter((d) => !d.deleted_at);
    return {
      generated_at: new Date().toISOString(),
      categories: this.categories.map((c) => {
        const inside = this.descendantIds(c.id);
        const docs = live.filter((d) => inside.has((d.category ?? this.refOf(1)).id));
        return { id: c.id, parent_id: c.parent_id, name: c.name, color_index: c.color_index, documents: docs.length, commits: docs.reduce((n, d) => n + (this.commitLog.get(d.id)?.length ?? 0), 0) };
      }),
    };
  }

  async getYggTree(query: YggTreeQuery = {}): Promise<YggTree> {
    this.record("getYggTree", query);
    const perDoc = Math.min(query.limit_per_document ?? 30, 100);
    const max = query.max_documents ?? 200;
    if (query.direct_category_ids) return this.directTree(query.direct_category_ids, query.max_per_category ?? 12, perDoc);
    const anchor = query.category_id;
    if (anchor !== undefined && !this.categories.some((c) => c.id === anchor)) throw new ApiError(404, "category.not_found");
    const inside = anchor !== undefined ? this.descendantIds(anchor) : null;
    const live = this.documents.filter((d) => !d.deleted_at && (!inside || (d.category !== null && inside.has(d.category.id))));
    const count = (d: DocumentDetail) => this.commitLog.get(d.id)?.length ?? 0;
    const lastOrder = (d: DocumentDetail) => this.commitLog.get(d.id)?.at(-1)?.order ?? 0;
    // 서버 규칙(FR106): 변경이 많은 자료부터, 같으면 최근에 바뀐 것부터
    const shown = new Set([...live].sort((a, b) => count(b) - count(a) || lastOrder(b) - lastOrder(a)).slice(0, max).map((d) => d.id));
    const byTop = new Map<number, YggTreeBranch>();
    for (const d of [...live].sort((a, b) => a.id - b.id)) {
      if (!shown.has(d.id)) continue;
      const ref = d.category ?? this.refOf(1);
      // 큰 가지: 필터가 없으면 맨 위 카테고리, 있으면 그 카테고리의 바로 아래(바로 든 자료는 그 카테고리)
      const at = anchor !== undefined ? ref.path.findIndex((p) => p.id === anchor) : -1;
      const top = (at >= 0 ? ref.path[Math.min(at + 1, ref.path.length - 1)] : ref.path[0]) ?? { id: ref.id, name: ref.name };
      const topCat = this.categories.find((c) => c.id === top.id);
      let branch = byTop.get(top.id);
      if (!branch) {
        branch = { category: { id: top.id, name: top.name, color_index: topCat?.color_index ?? ref.color_index }, documents: [] };
        byTop.set(top.id, branch);
      }
      const commits = this.commitLog.get(d.id) ?? [];
      branch.documents.push({
        document: { id: d.id, title: d.title, kind: d.kind, language: languageOfName(this.originalAt(commits, commits.length - 1)?.name), category_path: ref.path.map((p) => p.name) },
        total_commits: commits.length,
        commits: commits.slice(-perDoc).map((c) => this.commitView(d, c)),
      });
    }
    return {
      generated_at: new Date().toISOString(),
      total_documents: live.length,
      shown_documents: shown.size,
      branches: [...byTop.entries()].sort((a, b) => a[0] - b[0]).map(([, b]) => b),
      storage: this.storageNow(),
    };
  }

  /** 가지 화면: 그 카테고리들에 바로 든 자료만, 카테고리마다 변경이 많은 순으로 max 개(서버 약속과 같은 규칙) */
  private directTree(ids: number[], maxPer: number, perDoc: number): YggTree {
    const per = Math.max(1, Math.min(80, maxPer));
    const want = [...new Set(ids.slice(0, 50))].sort((a, b) => a - b);
    const count = (d: DocumentDetail) => this.commitLog.get(d.id)?.length ?? 0;
    const lastOrder = (d: DocumentDetail) => this.commitLog.get(d.id)?.at(-1)?.order ?? 0;
    let total = 0;
    const branches: YggTreeBranch[] = [];
    for (const id of want) {
      const cat = this.categories.find((c) => c.id === id);
      if (!cat) continue;
      const inside = this.documents.filter((d) => !d.deleted_at && (d.category ?? this.refOf(1)).id === id);
      total += inside.length;
      if (!inside.length) continue;
      const shown = [...inside].sort((a, b) => count(b) - count(a) || lastOrder(b) - lastOrder(a) || a.id - b.id).slice(0, per);
      branches.push({
        category: { id, name: cat.name, color_index: cat.color_index },
        documents: shown.map((d) => {
          const commits = this.commitLog.get(d.id) ?? [];
          const ref = d.category ?? this.refOf(1);
          return {
            document: { id: d.id, title: d.title, kind: d.kind, language: languageOfName(this.originalAt(commits, commits.length - 1)?.name), category_path: ref.path.map((p) => p.name) },
            total_commits: commits.length,
            commits: commits.slice(-perDoc).map((c) => this.commitView(d, c)),
          };
        }),
      });
    }
    return { generated_at: new Date().toISOString(), total_documents: total, shown_documents: branches.reduce((n, b) => n + b.documents.length, 0), branches, storage: this.storageNow() };
  }

  async getYggLog(query: YggLogQuery = {}): Promise<YggLog> {
    this.record("getYggLog", query);
    const ids = query.category_id !== undefined ? this.descendantIds(query.category_id) : null;
    const rows: { d: DocumentDetail; c: FakeCommit }[] = [];
    for (const d of this.documents) {
      if (d.deleted_at) continue;
      if (query.document_id !== undefined && d.id !== query.document_id) continue;
      if (ids && !(d.category && (ids.has(d.category.id) || d.category.path.some((p) => ids.has(p.id))))) continue;
      for (const c of this.commitLog.get(d.id) ?? []) if (!query.actor || c.commit.actor.kind === query.actor) rows.push({ d, c });
    }
    rows.sort((a, b) => b.c.commit.at.localeCompare(a.c.commit.at) || b.c.order - a.c.order);
    const start = query.cursor ? Number(query.cursor) : 0;
    if (!Number.isInteger(start) || start < 0) throw new ApiError(400, "cursor.invalid");
    const end = start + Math.min(query.limit ?? 50, 200);
    return { items: rows.slice(start, end).map((r) => this.commitView(r.d, r.c)), next_cursor: end < rows.length ? String(end) : null };
  }

  async getYggDiff(query: YggDiffQuery): Promise<YggDiff> {
    this.record("getYggDiff", query);
    const d = this.mustFind(query.document_id);
    const list = this.commitLog.get(d.id) ?? [];
    const toIdx = list.findIndex((c) => c.commit.id === query.to);
    if (toIdx < 0) throw new ApiError(404, "commit.not_found");
    let fromIdx = toIdx - 1;
    if (query.from !== undefined) {
      fromIdx = list.findIndex((c) => c.commit.id === query.from);
      if (fromIdx < 0) throw new ApiError(404, "commit.not_found");
    }
    const to = list[toIdx];
    const from = fromIdx >= 0 ? list[fromIdx] : null;
    const fields: YggDiff["fields"] = [];
    if (from) {
      const orig = (i: number) => {
        const o = this.originalAt(list, i);
        return o ? { name: o.name, size_bytes: o.size, hash: shortHash(`${o.name}|${o.size}`) + shortHash(`${o.size}|${o.name}`).slice(0, 5) } : null;
      };
      const pairs = [
        ["title", from.state.title, to.state.title],
        ["summary", from.state.summary, to.state.summary],
        ["keywords", from.state.keywords, to.state.keywords],
        ["category", from.state.category, to.state.category],
        ["original", orig(fromIdx), orig(toIdx)],
      ] as [YggDiff["fields"][number]["field"], never, never][];
      for (const [field, before, after] of pairs) if (JSON.stringify(before) !== JSON.stringify(after)) fields.push({ field, before, after } as YggDiff["fields"][number]);
    }
    const beforeBody = from?.state.body ?? "";
    // 두 쪽 모두 글이 없으면(변환 전 자료 등) 비교할 글이 없다
    const comparable = !(beforeBody === "" && to.state.body === "");
    const body = comparable ? bodyDiff(beforeBody, to.state.body) : { added: 0, removed: 0, truncated: false, old_total_lines: 0, new_total_lines: 0, hunks: [] };
    return {
      document_id: d.id,
      from: from ? this.commitView(d, from) : null,
      to: this.commitView(d, to),
      fields,
      body: { comparable, added: body.added, removed: body.removed, truncated: body.truncated, old_total_lines: body.old_total_lines, new_total_lines: body.new_total_lines, hunks: body.hunks },
    };
  }

  /** 모든 버전을 따로 저장했을 때(raw)와, 같은 내용은 한 번만·앞 버전과 다른 줄만 저장했을 때(stored)의 크기를 어림한다 */
  private storageNow(): YggStorage {
    let raw = 0;
    let stored = 0;
    let full = 0;
    let delta = 0;
    let dup = this.deduplicated;
    const seen = new Set<string>();
    for (const [docId, list] of this.commitLog) {
      const doc = this.documents.find((x) => x.id === docId);
      if (!doc || doc.deleted_at) continue;
      let prevBody: string | null = null;
      list.forEach((c, i) => {
        const body = c.state.body;
        const size = byteLength(body);
        raw += size;
        if (seen.has(body)) {
          dup += 1;
        } else {
          seen.add(body);
          if (prevBody === null || i % 10 === 0) {
            full += 1;
            stored += Math.ceil(size * 0.45) + 2;
          } else {
            delta += 1;
            const a = new Set(splitLines(prevBody));
            const changed = splitLines(body).filter((l) => !a.has(l)).join("\n");
            stored += Math.ceil(byteLength(changed) * 0.6) + 2;
          }
        }
        prevBody = body;
      });
    }
    const files = this.documents.filter((x) => !x.deleted_at && x.has_original);
    const storedBytes = Math.min(stored, raw);
    return {
      objects: full + delta,
      full_objects: full,
      delta_objects: delta,
      raw_bytes: raw,
      stored_bytes: storedBytes,
      saved_ratio: raw > 0 ? Math.max(0, 1 - storedBytes / raw) : 0,
      deduplicated: dup,
      originals: { files: files.length, bytes: files.reduce((n, x) => n + (x.size_bytes ?? 0), 0) },
    };
  }

  async getYggStorage(): Promise<YggStorage> {
    this.record("getYggStorage");
    return this.storageNow();
  }

  async uploadRevision(id: number, file: File): Promise<DocumentDetail> {
    this.record("uploadRevision", id, file.name);
    const d = this.mustFind(id);
    if (file.size === 0) throw new ApiError(400, "upload.empty");
    if (file.size > MAX_BYTES) throw new ApiError(413, "upload.too_large");
    const key = `${file.name}:${file.size}`;
    if (this.docFingerprint.get(id) === key) throw new ApiError(409, "revision.unchanged");
    for (const [other, k] of this.docFingerprint) {
      if (other !== id && k === key && this.documents.some((x) => x.id === other && !x.deleted_at)) throw new ApiError(409, "document.duplicate");
    }
    const before = this.snapshotOf(d);
    this.docFingerprint.set(id, key);
    d.original_name = file.name;
    d.size_bytes = file.size;
    d.mime = file.type || d.mime;
    d.has_original = true;
    d.status = "queued";
    d.body_markdown = `${d.body_markdown}\n새 버전 ${file.name} (${file.size} B)`;
    d.row_version += 1;
    d.updated_at = new Date().toISOString();
    this.recordVersion(d, before, this.me(), null, "revision_uploaded", ["original"], { name: file.name, size: file.size });
    this.logAudit("document.revision_uploaded", this.docTarget(d));
    return structuredClone(d);
  }

  revisionOriginalUrl(id: number, commitId: string): string {
    return `/api/documents/${id}/revisions/${commitId}/original`;
  }
}

/** 서버 없이 화면을 둘러볼 때(`VITE_FAKE_API=1`) 쓰는 예시 자료 */
export function createDemoFake(): FakeApi {
  const fake = new FakeApi({ progressOnRead: true, aiAvailable: false });
  const mkt = fake.addCategory({ name: "마케팅" });
  const brand = fake.addCategory({ name: "브랜드", parent_id: mkt.id, depth: 2 });
  const sci = fake.addCategory({ name: "자연과학" });
  fake.seedDocument({ title: "브랜드 리뉴얼 사례 모음", category_id: brand.id, keywords: ["브랜드", "리뉴얼"], category_reason: "브랜드 리뉴얼 사례를 다뤄 브랜드로 분류" });
  fake.seedDocument({ title: "은하 형성 이론", category_id: sci.id, keywords: ["은하"] });
  fake.seedDocument({ title: "회의 메모", kind: "memo", category_id: 1, original_name: null });
  // 카테고리와 변경 로그, 휴지통 화면을 둘러볼 수 있게 4단계 나무와 기록을 넣어 둔다
  const cases = fake.addCategory({ name: "사례", parent_id: brand.id, is_new: true });
  const abroad = fake.addCategory({ name: "해외", parent_id: cases.id });
  fake.seedDocument({ title: "해외 리뉴얼 사례", category_id: abroad.id, category_reason: "해외 사례를 다뤄 분류" });
  const old = fake.seedDocument({ title: "오래된 초안", category_id: sci.id });
  void fake.deleteDocument(old.id);
  fake.logAudit("document.analyzed", { type: "document", id: 1, title: "브랜드 리뉴얼 사례 모음" }, { kind: "ai", login_id: "owner", on_behalf_of: "owner" });
  // Yggdrasil Diff 를 둘러볼 수 있게 변경 이력을 쌓는다(자료마다 고치기, AI 정리, 되돌리기가 섞여 있다)
  const law = fake.addCategory({ name: "법률" });
  const docs = [
    ...["계약서 검토 노트", "개인정보 처리 방침", "판례 요약"].map((title) => fake.seedDocument({ title, category_id: law.id, body_markdown: "# " + title + "\n\n첫째 줄\n둘째 줄\n셋째 줄\n넷째 줄\n다섯째 줄" })),
    ...fake.documents.filter((d) => !d.deleted_at && d.title !== "오래된 초안"),
  ];
  docs.forEach((d, i) => {
    for (let n = 0; n < 2 + (i % 4); n++) {
      const cur = fake.documents.find((x) => x.id === d.id)!;
      void fake.updateDocument(d.id, { row_version: cur.row_version, body_markdown: `${cur.body_markdown}\n고친 줄 ${n + 1}`, ...(n === 1 ? { title: `${cur.title} (개정)` } : {}) });
      if (n % 2 === 1) fake.seedChangeSet("analyze", [d.id], (x) => void (x.summary = `${x.title} AI 요약 ${n}`));
    }
    if (i % 3 === 0) {
      const vn = fake.versionLog.get(d.id)?.length ?? 0;
      if (vn > 1) void fake.restoreVersion(d.id, vn - 1);
    }
  });
  return fake;
}
