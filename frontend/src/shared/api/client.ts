// 서버와 주고받는 유일한 창구. 화면 코드는 서버 주소를 직접 부르지 않는다.
// 상태를 바꾸는 요청에도 전용 헤더가 붙는다(설계 §2.3).
export const REQUESTED_WITH = "galaxy-archive";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string | null,
  ) {
    super(code ?? `http.${status}`);
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Requested-With", REQUESTED_WITH);
  const response = await fetch(path, { ...init, headers });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, body && typeof body.code === "string" ? body.code : null);
  }
  return body as T;
}
