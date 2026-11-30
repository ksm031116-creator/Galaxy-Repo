// docs/API_CONTRACT.md 의 모양을 그대로 옮긴 형식. 계약이 바뀌면 이 파일과 문서를 함께 고친다.

export type DocumentKind = "file" | "url" | "memo" | "paper";

export type DocumentStatus =
  | "queued"
  | "converting"
  | "indexing"
  | "analyzing"
  | "waiting_ai"
  | "done"
  | "convert_failed"
  | "ai_failed";

export interface CategoryPathItem {
  id: number;
  name: string;
}

export interface CategoryRef {
  id: number;
  name: string;
  color_index: number;
  path: CategoryPathItem[];
}

export interface DocumentSummary {
  id: number;
  kind: DocumentKind;
  title: string;
  original_name: string | null;
  mime: string | null;
  size_bytes: number | null;
  status: DocumentStatus;
  status_detail: string | null;
  summary: string | null;
  keywords: string[];
  partial_summary: boolean;
  category: CategoryRef | null;
  uploaded_by: { id: number; login_id: string } | null;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
}

export interface Locks {
  title: boolean;
  summary: boolean;
  category: boolean;
}

export interface DocumentDetail extends DocumentSummary {
  body_markdown: string;
  source_url: string | null;
  category_reason: string | null;
  category_by: "ai" | "user" | null;
  locks: Locks;
  row_version: number;
  has_original: boolean;
  converter: string | null;
  quality_note: string | null;
}

export interface DocumentList {
  items: DocumentSummary[];
  next_cursor: string | null;
  total: number;
}

export interface DocumentQuery {
  category_id?: number;
  /** true 이면 아래 카테고리의 자료도 함께 받는다 */
  include_descendants?: boolean;
  status?: DocumentStatus;
  kind?: DocumentKind;
  limit?: number;
  cursor?: string;
}

export type UploadResultKind = "created" | "duplicate" | "in_trash" | "rejected";

export interface UploadResult {
  file_name: string;
  result: UploadResultKind;
  document: DocumentSummary | null;
  error_code: string | null;
}

export interface DocumentPatch {
  row_version: number;
  title?: string;
  summary?: string;
  keywords?: string[];
  category_id?: number;
  body_markdown?: string;
  locks?: Partial<Locks>;
}

export interface SearchResult {
  document: DocumentSummary;
  score: number;
  excerpt: string;
  excerpt_from: "body" | "meta";
  heading_path: string | null;
}

export interface SearchResponse {
  query: string;
  semantic_available: boolean;
  results: SearchResult[];
}

export interface SearchOptions {
  limit?: number;
  category_id?: number;
  kind?: DocumentKind;
}

export type JobStatus = "queued" | "running" | "done" | "failed" | "waiting_quota";

export interface AnswerCitation {
  document_id: number;
  title: string;
  quote: string;
  heading_path: string | null;
}

export interface AnswerResult {
  found: boolean;
  answer: string;
  citations: AnswerCitation[];
}

export interface Job {
  id: number;
  kind: string;
  status: JobStatus;
  error_code: string | null;
  result: AnswerResult | Record<string, unknown> | null;
}

export interface Category {
  id: number;
  parent_id: number | null;
  name: string;
  description: string | null;
  depth: number;
  color_index: number;
  document_count: number;
  is_new: boolean;
  is_uncategorized: boolean;
}

export interface StatusResponse {
  ai: { available: boolean; reason: string | null };
  queue: { ingest: number; ai: number };
  documents: { total: number; processing: number; failed: number };
}

export interface SessionResponse {
  mode: "single_owner" | "accounts";
  setup_required: boolean;
  /** 최초 설정이 필요할 때만 서버가 알려 주는 소유자 아이디 */
  setup_owner_login_id?: string;
  user: { id: number; login_id: string; role: string } | null;
}

/** 계약 "계정에 대한 보충"의 상태 값(설계서 §4.1). */
export type AccountStatus = "setup_pending" | "pending" | "approved" | "rejected" | "suspended" | "deleted";

export interface AccountItem {
  id: number;
  login_id: string;
  role: "owner" | "member";
  status: AccountStatus;
  created_at: string;
}

export interface Credentials {
  login_id: string;
  password: string;
}

export type ActorKind = "user" | "ai" | "system";

export interface AuditEntry {
  id: number;
  at: string;
  actor: { kind: ActorKind; login_id: string | null; on_behalf_of?: string | null };
  action: string;
  target: { type: string; id: number | null; title: string | null } | null;
  detail: Record<string, unknown>;
}

export interface AuditQuery {
  /** 행위자 종류(user, ai, system) */
  actor?: ActorKind;
  /** 로그인 아이디로 거른다 */
  login_id?: string;
  action?: string;
  document_id?: number;
  limit?: number;
  cursor?: string;
}

export interface AuditList {
  items: AuditEntry[];
  next_cursor: string | null;
}

export interface TrashItem extends DocumentSummary {
  purge_at: string;
}

/** 화면이 서버와 이야기하는 유일한 약속. 진짜(http)와 가짜(fake)가 같은 모양을 구현한다. */
export interface Api {
  getStatus(): Promise<StatusResponse>;
  getSession(): Promise<SessionResponse>;
  listDocuments(query?: DocumentQuery): Promise<DocumentList>;
  getDocument(id: number): Promise<DocumentDetail>;
  uploadFiles(files: File[]): Promise<{ items: UploadResult[] }>;
  addUrl(url: string): Promise<{ document: DocumentSummary }>;
  addMemo(input: { title?: string; text: string }): Promise<{ document: DocumentSummary }>;
  updateDocument(id: number, patch: DocumentPatch): Promise<DocumentDetail>;
  deleteDocument(id: number): Promise<void>;
  reanalyze(id: number): Promise<{ job_id: number }>;
  retry(id: number): Promise<{ job_id: number }>;
  originalUrl(id: number): string;
  search(q: string, options?: SearchOptions): Promise<SearchResponse>;
  requestAnswer(question: string): Promise<{ job_id: number }>;
  getJob(id: number): Promise<Job>;
  listCategories(): Promise<{ items: Category[] }>;
  setup(input: { setup_code: string; password: string }): Promise<void>;
  register(input: Credentials): Promise<void>;
  login(input: Credentials): Promise<void>;
  logout(): Promise<void>;
  listAccounts(): Promise<{ items: AccountItem[] }>;
  approveAccount(id: number): Promise<void>;
  rejectAccount(id: number): Promise<void>;
  listAudit(query?: AuditQuery): Promise<AuditList>;
  listTrash(): Promise<{ items: TrashItem[] }>;
  restoreTrash(id: number): Promise<DocumentDetail>;
  purgeTrash(id: number): Promise<void>;
}
