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
  user: { id: number; login_id: string; role: string } | null;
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
}
