import { ApiError } from "./client";
import type {
  AccountItem,
  AccountStatus,
  ActorKind,
  AnswerResult,
  Api,
  AuditEntry,
  AuditList,
  AuditQuery,
  Credentials,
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

const MAX_BYTES = 100 * 1024 * 1024;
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
      ...rest,
    };
    this.documents.unshift(doc);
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
    if (d.status === "waiting_ai" && this.options.aiAvailable) d.status = "analyzing";
    const i = PROCESSING_ORDER.indexOf(d.status);
    if (i < 0 || d.status === "done") return;
    const next = PROCESSING_ORDER[i + 1];
    if (d.status === "queued" && d.original_name && UNSUPPORTED_EXT.some((e) => d.original_name!.toLowerCase().endsWith(e))) {
      d.status = "convert_failed";
      d.status_detail = "convert.unsupported";
    } else if (next === "done") {
      d.status = "done";
      d.summary = `${d.title} 요약`;
      d.status_detail = null;
    } else if (next === "analyzing" && !this.options.aiAvailable) {
      d.status = "waiting_ai";
      d.status_detail = this.options.aiReason ?? "ai.no_token";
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
    const { body_markdown, source_url, category_reason, category_by, locks, row_version, has_original, converter, quality_note, ...s } = d;
    void body_markdown; void source_url; void category_reason; void category_by; void locks; void row_version; void has_original; void converter; void quality_note;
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
    return structuredClone(d);
  }

  async purgeTrash(id: number): Promise<void> {
    this.record("purgeTrash", id);
    this.requireOwner();
    const d = this.mustFindInTrash(id);
    this.documents = this.documents.filter((x) => x.id !== id);
    this.purgeAt.delete(id);
    this.logAudit("document.purged", this.docTarget(d));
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
  return fake;
}
