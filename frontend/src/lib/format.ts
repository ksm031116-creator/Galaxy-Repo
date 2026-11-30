/** 날짜·크기 표시. 언어에 맞는 표시는 브라우저 표준 기능(Intl)에 맡긴다. 저장은 UTC. */
export function formatDate(iso: string, lang = "ko"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(lang, { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }).format(d);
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
