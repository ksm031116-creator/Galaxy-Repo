// 주소의 ?demo=N (시험용 가짜 별 N개)과 ?q=검색어
export interface GalaxyParams {
  demo: number | null;
  q: string;
}

export const MAX_DEMO = 20000;

export function parseGalaxyParams(search: string): GalaxyParams {
  const p = new URLSearchParams(search);
  const raw = Number(p.get("demo"));
  const demo = Number.isFinite(raw) && raw >= 1 ? Math.min(MAX_DEMO, Math.floor(raw)) : null;
  return { demo, q: (p.get("q") ?? "").trim() };
}

/** 검색어를 주소에 반영한 새 search 문자열. 비면 q 를 지운다. */
export function withQueryParam(search: string, q: string): string {
  const p = new URLSearchParams(search);
  if (q) p.set("q", q);
  else p.delete("q");
  const s = p.toString();
  return s ? `?${s}` : "";
}
