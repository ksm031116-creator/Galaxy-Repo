import { emitAuthRequired } from "./authEvents";

// 서버와 주고받는 유일한 창구. 화면 코드는 서버 주소를 직접 부르지 않는다.
// 상태를 바꾸는 요청에도 전용 헤더가 붙는다(설계 §2.3).
export const REQUESTED_WITH = "galaxy-archive";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string | null,
    public readonly detail: Record<string, unknown> | null = null,
  ) {
    super(code ?? `http.${status}`);
  }
}

/** 계약의 오류 모양 `{ "error": { "code", "detail" } }` 를 읽는다. 예전 뼈대의 `{ "code" }` 도 받아 준다. */
function readError(body: unknown): { code: string | null; detail: Record<string, unknown> | null } {
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    const inner = b.error && typeof b.error === "object" ? (b.error as Record<string, unknown>) : b;
    const code = typeof inner.code === "string" ? inner.code : null;
    const detail = inner.detail && typeof inner.detail === "object" ? (inner.detail as Record<string, unknown>) : null;
    return { code, detail };
  }
  return { code: null, detail: null };
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Requested-With", REQUESTED_WITH);
  const response = await fetch(path, { ...init, headers });
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const { code, detail } = readError(body);
    if (response.status === 401 && code === "auth.required") emitAuthRequired();
    throw new ApiError(response.status, code, detail);
  }
  return body as T;
}

export function jsonInit(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}
