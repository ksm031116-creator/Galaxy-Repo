// 가짜 서버가 Yggdrasil Diff 응답을 만들 때 쓰는 순수 계산(줄 비교, 커밋 번호, 저장 크기 추정).
import type { DiffHunk, DiffLine } from "./types";

export const MAX_DIFF_LINES = 5000;
const CONTEXT = 3;

/** 문자열에서 만든 7글자 번호(git 처럼 같은 입력은 같은 번호). 암호용이 아니라 모양만 맞춘 시험용 해시다. */
export function shortHash(input: string): string {
  let h1 = 0xdeadbeef;
  let h2 = 0x41c6ce57;
  for (let i = 0; i < input.length; i++) {
    const ch = input.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return ((h2 >>> 0).toString(16).padStart(8, "0") + (h1 >>> 0).toString(16).padStart(8, "0")).slice(0, 7);
}

const LANGUAGES: Record<string, string> = { py: "python", js: "javascript", jsx: "javascript", ts: "typescript", tsx: "typescript", java: "java", c: "c", h: "c", cpp: "cpp", cs: "csharp", go: "go", rs: "rust", rb: "ruby", php: "php", sql: "sql", sh: "bash", json: "json", yml: "yaml", yaml: "yaml", toml: "toml", ini: "ini", xml: "xml", html: "html", css: "css" };

/** 원본 파일 이름의 확장자로 본 언어 이름(코드·설정 파일이 아니면 null) */
export function languageOfName(name: string | null | undefined): string | null {
  const ext = name?.split(".").pop()?.toLowerCase();
  return name && name.includes(".") && ext ? (LANGUAGES[ext] ?? null) : null;
}

export function splitLines(text: string): string[] {
  if (text === "") return [];
  return text.replace(/\r\n/g, "\n").split("\n");
}

type Op = { op: " " | "-" | "+"; text: string };

/** 줄 단위 최장 공통 부분열로 비교한다(시험 자료는 작아서 이 정도로 충분하다). */
function diffOps(a: string[], b: string[]): Op[] {
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start++;
  let endA = a.length;
  let endB = b.length;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA--;
    endB--;
  }
  const mid: Op[] = [];
  const x = a.slice(start, endA);
  const y = b.slice(start, endB);
  const lcs: number[][] = Array.from({ length: x.length + 1 }, () => new Array<number>(y.length + 1).fill(0));
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) lcs[i][j] = x[i] === y[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  let i = 0;
  let j = 0;
  while (i < x.length && j < y.length) {
    if (x[i] === y[j]) {
      mid.push({ op: " ", text: x[i] });
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) mid.push({ op: "-", text: x[i++] });
    else mid.push({ op: "+", text: y[j++] });
  }
  while (i < x.length) mid.push({ op: "-", text: x[i++] });
  while (j < y.length) mid.push({ op: "+", text: y[j++] });
  return [...a.slice(0, start).map((text) => ({ op: " " as const, text })), ...mid, ...a.slice(endA).map((text) => ({ op: " " as const, text }))];
}

export interface BodyDiff {
  old_total_lines: number;
  new_total_lines: number;
  added: number;
  removed: number;
  truncated: boolean;
  hunks: DiffHunk[];
}

/** 바뀐 곳 앞뒤 3줄씩만 담은 hunk 목록(계약의 Diff.body). */
export function bodyDiff(before: string, after: string): BodyDiff {
  const ops = diffOps(splitLines(before), splitLines(after));
  let oldNo = 0;
  let newNo = 0;
  const lines: DiffLine[] = ops.map((o) => {
    if (o.op === " ") {
      oldNo++;
      newNo++;
      return { op: " ", old_no: oldNo, new_no: newNo, text: o.text };
    }
    if (o.op === "-") {
      oldNo++;
      return { op: "-", old_no: oldNo, new_no: null, text: o.text };
    }
    newNo++;
    return { op: "+", old_no: null, new_no: newNo, text: o.text };
  });
  const added = lines.filter((l) => l.op === "+").length;
  const removed = lines.filter((l) => l.op === "-").length;
  // 바뀐 줄에서 3줄 안에 있는 줄을 모은다
  const keep = new Array<boolean>(lines.length).fill(false);
  lines.forEach((l, i) => {
    if (l.op === " ") return;
    for (let k = Math.max(0, i - CONTEXT); k <= Math.min(lines.length - 1, i + CONTEXT); k++) keep[k] = true;
  });
  const hunks: DiffHunk[] = [];
  let cur: DiffLine[] | null = null;
  let shown = 0;
  let truncated = false;
  for (let i = 0; i < lines.length; i++) {
    if (!keep[i]) {
      cur = null;
      continue;
    }
    if (shown >= MAX_DIFF_LINES) {
      truncated = true;
      break;
    }
    if (!cur) {
      cur = [];
      hunks.push({ old_start: 0, old_lines: 0, new_start: 0, new_lines: 0, lines: cur });
    }
    cur.push(lines[i]);
    shown++;
  }
  for (const h of hunks) {
    h.old_lines = h.lines.filter((l) => l.op !== "+").length;
    h.new_lines = h.lines.filter((l) => l.op !== "-").length;
    h.old_start = h.lines.find((l) => l.old_no !== null)?.old_no ?? 0;
    h.new_start = h.lines.find((l) => l.new_no !== null)?.new_no ?? 0;
  }
  return { added, removed, truncated, old_total_lines: splitLines(before).length, new_total_lines: splitLines(after).length, hunks };
}

export function byteLength(text: string): number {
  return new TextEncoder().encode(text).length;
}
