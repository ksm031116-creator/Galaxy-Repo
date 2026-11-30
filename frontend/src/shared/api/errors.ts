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
  "paper.no_open_access",
  "paper.not_found",
  "convert.unsupported",
  "convert.timeout",
  "convert.failed",
  "convert.encrypted",
  "fetch.failed",
] as const;

export type KnownErrorCode = (typeof ERROR_CODES)[number];

const known = new Set<string>(ERROR_CODES);

/** 코드 -> 언어 파일 키. 모르는 코드는 일반 문구(`errors.unknown`)로 보낸다. */
export function errorKey(code: string | null | undefined): string {
  if (code && known.has(code)) return `errors.${code}`;
  return "errors.unknown";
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
