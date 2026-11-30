import { ApiError } from "./client";
import type {
  AnswerResult,
  Api,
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
}

interface FakeJob extends Job {
  question?: string;
  polls: number;
}

/**
 * 계약(docs/API_CONTRACT.md)을 그대로 따르는 메모리 속 가짜 서버.
 * 시험과 서버 없이 화면을 볼 때만 쓴다.
 */
export class FakeApi implements Api {
  documents: DocumentDetail[] = [];
  categories: Category[] = [];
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
      session: { mode: "single_owner", setup_required: false, user: { id: 1, login_id: "owner", role: "owner" } },
      ...options,
    };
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
    const cat: Category = {
      id,
      parent_id: null,
      description: null,
      depth: 1,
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

  // ---- 내부 ----
  private record(method: string, ...args: unknown[]) {
    this.calls.push({ method, args });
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
    if (query.category_id !== undefined) items = items.filter((d) => d.category?.id === query.category_id);
    if (query.status) items = items.filter((d) => d.status === query.status);
    if (query.kind) items = items.filter((d) => d.kind === query.kind);
    const limit = Math.min(query.limit ?? 50, 200);
    return { items: items.slice(0, limit).map((d) => this.summaryOf(d)), next_cursor: null, total: items.length };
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
    return structuredClone(d);
  }

  async deleteDocument(id: number): Promise<void> {
    this.record("deleteDocument", id);
    this.mustFind(id).deleted_at = new Date().toISOString();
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
    return this.newJob("analyze");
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
      job.status = "done";
    }
    const { question, polls, ...pub } = job;
    void question; void polls;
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
  return fake;
}
