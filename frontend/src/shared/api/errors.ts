import { ApiError } from "./client";

/**
 * 서버가 돌려줄 수 있는 모든 코드(API_CONTRACT.md 와 상태 이유 코드).
 * 화면 문구는 locales 의 `errors.<코드>` 에 있다. 새 코드를 더하면 양쪽 언어 파일에도 더한다
 * (tests/errors.test.ts 가 빠진 것을 찾는다).
 */
export const ERROR_CODES = [
  "upload.empty",
  "upload.too_large",
  "url.invalid",
  "url.blocked",
  "memo.empty",
  "input.invalid",
  "auth.required",
  "auth.forbidden",
  "auth.bad_credentials",
  "auth.pending",
  "auth.rejected",
  "auth.locked",
  "auth.id_taken",
  "auth.too_many_requests",
  "setup.bad_code",
  "password.too_short",
  "account.not_found",
  "request.bad_host",
  "request.bad_origin",
  "document.not_found",
  "job.not_found",
  "category.not_found",
  "category.not_empty",
  "category.protected",
  "document.duplicate",
  "document.in_trash",
  "document.conflict",
  "ai.unavailable",
  "ai.no_token",
  "ai.quota",
  "ai.login_failed",
  "ai.member_disabled",
  "ai.quota_exceeded",
  "change_set.already_reverted",
  "change_set.not_found",
  "version.not_found",
  "commit.not_found",
  "revision.unchanged",
  "revision.no_original",
  "paper.no_open_access",
  "paper.not_found",
  "convert.unsupported",
  "convert.timeout",
  "convert.failed",
  "convert.encrypted",
  "fetch.failed",
  "document.busy",
  "document.invalid",
  "cursor.invalid",
  "search.invalid",
  "question.invalid",
  "request.invalid",
  "request.missing_header",
  "request.not_found",
  "request.method_not_allowed",
  "auth.login_id_invalid",
  "password.too_long",
  "account.invalid_state",
  "audit.invalid",
  "auth.mode_disabled",
  "backup.dump_failed",
  "backup.invalid",
  "backup.not_found",
  "backup.restore_failed",
  "convert.archive_too_large",
  "convert.corrupt",
  "convert.encoding",
  "convert.error",
  "convert.hwp_failed",
  "convert.hwpx_failed",
  "convert.memory",
  "convert.scanned",
  "convert.short",
  "fetch.blocked",
  "fetch.empty",
  "fetch.timeout",
  "fetch.too_large",
  "paper.pdf_too_large",
  "paper.rate_limited",
  "paper.source_unavailable",
] as const;

export type KnownErrorCode = (typeof ERROR_CODES)[number];

const known = new Set<string>(ERROR_CODES);

/** 코드 -> 언어 파일 키. 모르는 코드는 일반 문구(`errors.unknown`)로 보낸다. */
export function errorKey(code: string | null | undefined): string {
  if (code && known.has(code)) return `errors.${code}`;
  return "errors.unknown";
}

/** 화면에 보일 오류 문장. 로그인 지연(auth.locked)은 기다릴 시간을 넣어 준다. */
export function errorMessage(t: (key: string, options?: Record<string, unknown>) => string, error: unknown): string {
  const code = codeOf(error);
  if (code === "auth.locked" && error instanceof ApiError && typeof error.detail?.retry_after_seconds === "number") {
    return t("errors.auth.locked_wait", { seconds: error.detail.retry_after_seconds });
  }
  return t(errorKey(code));
}

/** HTTP 상태만 있고 코드가 없을 때를 포함해 오류 하나를 코드로 바꾼다. */
export function codeOf(error: unknown): string | null {
  if (error instanceof ApiError) {
    if (error.code) return error.code;
    if (error.status === 401) return "auth.required";
    if (error.status === 403) return "auth.forbidden";
    if (error.status === 404) return "document.not_found";
    if (error.status === 413) return "upload.too_large";
    if (error.status === 503) return "ai.unavailable";
  }
  return null;
}

/** 서버에 닿지 못한 경우(네트워크 오류)를 구분한다. */
export function isNetworkError(error: unknown): boolean {
  return !(error instanceof ApiError);
}
