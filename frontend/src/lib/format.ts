/** 날짜·크기 표시. 언어에 맞는 표시는 브라우저 표준 기능(Intl)에 맡긴다. 저장은 UTC. */
export function formatDate(iso: string, lang = "ko"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(lang, { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }).format(d);
}

/** 마우스를 올렸을 때 보여 줄 정확한 시각(내 컴퓨터의 시간대, 초까지) */
export function formatExact(iso: string, lang = "ko"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeStyle: "medium", hour12: false }).format(d);
}

/** 지금부터 대상 시각까지 남은 날수(올림). 이미 지났으면 0. */
export function daysUntil(iso: string, now: number = Date.now()): number {
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return 0;
  return Math.max(0, Math.ceil((t - now) / 86_400_000));
}

export function formatBytes(n: number | null | undefined): string {
  if (n === null || n === undefined) return "";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

/** 카테고리 번호(color_index)를 팔레트 번호 1~10 으로 바꾼다. 서버 값은 0부터라고 가정하고 10으로 나눈 나머지를 쓴다. */
export function paletteIndex(colorIndex: number): number {
  return ((colorIndex % 10) + 10) % 10; // 0..9
}
