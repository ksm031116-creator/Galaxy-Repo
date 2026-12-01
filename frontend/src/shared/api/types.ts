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

/** 논문 정보(계약 "논문 URL → PDF"). 논문이 아닌 자료는 `paper` 가 null 이다. */
export interface PaperInfo {
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  doi: string | null;
  arxiv_id: string | null;
  landing_url: string | null;
  pdf_url: string | null;
  open_access: boolean;
  license: string | null;
}

export interface DocumentDetail extends DocumentSummary {
  /** 오래된 서버가 이 값을 안 줄 수도 있어 읽을 때는 `?? null` 로 읽는다 */
  paper?: PaperInfo | null;
  body_markdown: string;
  source_url: string | null;
  category_reason: string | null;
  category_by: "ai" | "user" | null;
  locks: Locks;
  row_version: number;
  has_original: boolean;
  converter: string | null;
  quality_note: string | null;
  /** 분류 뿌리: AI 가 이 카테고리 아래에서만 분류한다(가져올 때 정한다). 없으면 null */
  category_root: { id: number; name: string; path: { id: number; name: string }[] } | null;
  /** 버전 되돌리기 응답에만 있다: 되돌리면서 생긴 알림 코드(예: `version.category_missing`) */
  restore_notes?: string[];
  /** 휴지통 복원 응답에만 있다: 분류가 바뀌었는지와 이유 */
  restore_detail?: RestoreDetail;
}

export interface RestoreDetail {
  category_changed: boolean;
  /** merged | ancestor | uncategorized */
  reason: string | null;
  original_category_id: number | null;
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

// ---- 순서 3: 버전, AI 작업 되돌리기 ----
/** 버전을 바꾼 사람(또는 AI). 계약 예시의 모양. */
export interface Version {
  version_no: number;
  at: string;
  changed_by: { kind: ActorKind; login_id: string | null };
  /**
   * 이 버전(= 바뀌기 "전"의 모습) 다음에 바뀐 항목: title, summary, keywords, category, body_markdown.
   * 버전 번호 N 은 N 번째 변경이 일어나기 전의 모습이다. 지금 모습은 목록에 없다.
   */
  fields: string[];
  change_set_id: number | null;
}

export interface VersionSnapshot {
  title: string;
  summary: string | null;
  keywords: string[];
  category: CategoryRef | null;
  /** AI 정리가 남긴 버전에는 본문이 없다(본문을 모르는 쪽이 만든 스냅샷) */
  body_markdown?: string;
  category_id?: number | null;
  category_reason?: string | null;
  locks?: Locks;
}

export interface VersionDetail {
  version: Version;
  snapshot: VersionSnapshot;
}

/** 서버는 analyze(다시 정리도 포함), category_review, revert 를 준다 */
export type ChangeSetKind = "analyze" | "category_review" | "revert" | "reanalyze";

export interface ChangeSet {
  id: number;
  kind: ChangeSetKind;
  at: string;
  actor: { kind: ActorKind; login_id: string | null; on_behalf_of?: string | null };
  /** 문장이 아니라 코드(예: `document.analyzed`, `category.reviewed`, `change_set.reverted`). 화면이 문장으로 바꾼다 */
  summary: string;
  item_count: number;
  reverted_at: string | null;
}

export interface ChangeSetList {
  items: ChangeSet[];
  next_cursor: string | null;
}

// ---- 순서 3: 토큰 한도와 사용량 ----
export interface UsageResponse {
  me: { used_today: number; limit_per_day: number | null; remaining: number | null; unlimited: boolean };
  /** 팀원에게는 null */
  team: { used_today: number; limit_per_day: number } | null;
  by_account: { account: { id: number; login_id: string; role: string }; used_today: number; used_week: number }[] | null;
}

export interface AdminSettings {
  member_ai_enabled: boolean;
  member_daily_tokens: number;
  team_daily_tokens: number;
  per_request_tokens: number;
}

// ---- 순서 3: 관련 자료, 백업 ----
export interface RelatedItem {
  document: DocumentSummary;
  score: number;
}

export interface BackupItem {
  name: string;
  size_bytes: number;
  created_at: string;
}


// ---- Yggdrasil Diff (docs/API_CONTRACT.md "Yggdrasil Diff") ----
export type CommitAction = "created" | "edited" | "analyzed" | "revision_uploaded" | "restored" | "reverted";
export type CommitField = "title" | "summary" | "keywords" | "category" | "body_markdown" | "original";

export interface Commit {
  id: string;
  document_id: number;
  document_title: string;
  seq: number;
  /** 그 변경 직전 모습을 담은 버전 번호. 처음 넣은 변경(created)은 null */
  version_no: number | null;
  is_head: boolean;
  /** 보여 주는 시각. 가져온 이력이면 원래 시각이다 */
  at: string;
  /** 가져온 이력에서 `at` 을 원래 시각으로 바꿔 보여 준 변경에만: 실제로 넣은 시각, 아니면 null */
  recorded_at: string | null;
  /** 가져온 이력에서 붙인 메모(없으면 null) */
  note: string | null;
  actor: { kind: ActorKind; login_id: string | null };
  action: CommitAction;
  fields: CommitField[];
  added_lines: number;
  removed_lines: number;
  has_original: boolean;
  /** 이 변경 직후의 모습을 담은 버전 번호(되돌리기에 쓴다). 가장 최근 변경(HEAD)은 null */
  restore_version_no: number | null;
  /** 코드·설정 파일에서 변환된 자료의 언어 이름(예: "python"), 아니면 null */
  document_language: string | null;
}

export interface YggStorage {
  objects: number;
  full_objects: number;
  delta_objects: number;
  raw_bytes: number;
  stored_bytes: number;
  saved_ratio: number;
  deduplicated: number;
  originals: { files: number; bytes: number };
}

export interface YggTreeDocument {
  document: { id: number; title: string; kind: DocumentKind; language: string | null; category_path: string[] };
  total_commits: number;
  /** 오래된 것부터 */
  commits: Commit[];
}

export interface YggTreeBranch {
  category: { id: number; name: string; color_index: number };
  documents: YggTreeDocument[];
}

export interface YggTree {
  generated_at: string;
  total_documents: number;
  shown_documents: number;
  branches: YggTreeBranch[];
  storage: YggStorage;
}

/** 첫 화면(카테고리 나무)용 카테고리 하나. documents·commits 는 아래 카테고리까지 합친 값(휴지통 제외) */
export interface YggOverviewCategory {
  id: number;
  parent_id: number | null;
  name: string;
  color_index: number;
  documents: number;
  commits: number;
}

export interface YggOverview {
  generated_at: string;
  categories: YggOverviewCategory[];
}

export interface YggTreeQuery {
  limit_per_document?: number;
  max_documents?: number;
  /** 그 카테고리와 아래의 자료만. 큰 가지는 그 카테고리의 바로 아래 카테고리들 */
  category_id?: number;
  /** 이 카테고리들에 바로 든 자료만(아래 카테고리의 자료는 빼고, 최대 50개). 있으면 category_id 는 쓰지 않는다. branches 는 카테고리마다 하나(자기 자신) */
  direct_category_ids?: number[];
  /** direct_category_ids 와 함께: 카테고리마다 변경이 많은 순으로 이만큼(1~80, 기본 12) */
  max_per_category?: number;
}

export interface YggLogQuery {
  document_id?: number;
  category_id?: number;
  actor?: ActorKind;
  limit?: number;
  cursor?: string;
}

export interface YggLog {
  items: Commit[];
  next_cursor: string | null;
}

export interface YggDiffQuery {
  document_id: number;
  to: string;
  from?: string;
}

export interface DiffLine {
  op: " " | "-" | "+";
  old_no: number | null;
  new_no: number | null;
  text: string;
}

export interface DiffHunk {
  old_start: number;
  old_lines: number;
  new_start: number;
  new_lines: number;
  lines: DiffLine[];
}

export interface YggOriginalValue {
  name: string;
  size_bytes: number;
  /** 지문 앞 12글자 */
  hash: string;
}

/** 항목별 값 모양. body_markdown 은 fields 에 오지 않는다(화면은 모르는 항목이 와도 죽지 않는다). */
export type YggFieldChange =
  | { field: "title" | "summary"; before: string | null; after: string | null }
  | { field: "keywords"; before: string[]; after: string[] }
  | { field: "category"; before: string[]; after: string[] }
  | { field: "original"; before: YggOriginalValue | null; after: YggOriginalValue | null };

export interface YggDiff {
  document_id: number;
  from: Commit | null;
  to: Commit;
  fields: YggFieldChange[];
  body: { comparable: boolean; added: number; removed: number; truncated: boolean; old_total_lines: number; new_total_lines: number; hunks: DiffHunk[] };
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
  deleteCategory(id: number): Promise<void>;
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
  listVersions(id: number): Promise<{ items: Version[] }>;
  getVersion(id: number, versionNo: number): Promise<VersionDetail>;
  restoreVersion(id: number, versionNo: number): Promise<DocumentDetail>;
  listChangeSets(query?: { limit?: number; cursor?: string }): Promise<ChangeSetList>;
  revertChangeSet(id: number): Promise<void>;
  getUsage(): Promise<UsageResponse>;
  getSettings(): Promise<AdminSettings>;
  updateSettings(patch: Partial<AdminSettings>): Promise<AdminSettings>;
  addPaper(url: string): Promise<{ document: DocumentSummary }>;
  listRelated(id: number, limit?: number): Promise<{ items: RelatedItem[] }>;
  listBackups(): Promise<{ items: BackupItem[] }>;
  createBackup(): Promise<{ job_id: number }>;
  getYggOverview(): Promise<YggOverview>;
  getYggTree(query?: YggTreeQuery): Promise<YggTree>;
  getYggLog(query?: YggLogQuery): Promise<YggLog>;
  getYggDiff(query: YggDiffQuery): Promise<YggDiff>;
  getYggStorage(): Promise<YggStorage>;
  uploadRevision(id: number, file: File): Promise<DocumentDetail>;
  revisionOriginalUrl(id: number, commitId: string): string;
}
