import type { DiffHunk, DiffLine } from "../../shared/api/types";

/** 한 줄 보기의 행 */
export type UnifiedRow = { kind: "line"; line: DiffLine } | { kind: "gap"; hidden: number };

/** 나란히 보기의 행: 왼쪽은 이전, 오른쪽은 이후 */
export type SplitRow =
  | { kind: "pair"; left: DiffLine | null; right: DiffLine | null }
  | { kind: "gap"; hidden: number };

/** 이 묶음 앞에 있는 옛 본문의 줄 수(순수 삽입은 old_start 가 "그 앞 줄 번호"다) */
function oldBefore(h: DiffHunk): number {
  return h.old_lines > 0 ? h.old_start - 1 : h.old_start;
}

/** 이 묶음까지 지나온 옛 본문의 줄 수 */
function oldThrough(h: DiffHunk): number {
  return h.old_lines > 0 ? h.old_start + h.old_lines - 1 : h.old_start;
}

/**
 * 묶음 앞(맨 앞과 묶음 사이)에 접힌 "그대로인 줄" 수와, 마지막 묶음 뒤에 접힌 줄 수를 센다.
 * 전체 줄 수(oldTotal)를 모르면 마지막 뒤는 0 으로 둔다.
 */
function gaps(hunks: DiffHunk[], oldTotal?: number): { before: number[]; after: number } {
  const before = hunks.map((h, i) => Math.max(0, oldBefore(h) - (i === 0 ? 0 : oldThrough(hunks[i - 1]))));
  const last = hunks[hunks.length - 1];
  const after = last && oldTotal !== undefined ? Math.max(0, oldTotal - oldThrough(last)) : 0;
  return { before, after };
}

export function unifiedRows(hunks: DiffHunk[], oldTotal?: number): UnifiedRow[] {
  const g = gaps(hunks, oldTotal);
  const rows: UnifiedRow[] = [];
  hunks.forEach((h, i) => {
    if (g.before[i] > 0) rows.push({ kind: "gap", hidden: g.before[i] });
    for (const line of h.lines) rows.push({ kind: "line", line });
  });
  if (g.after > 0) rows.push({ kind: "gap", hidden: g.after });
  return rows;
}

/** 연속한 지운 줄과 더한 줄을 위아래로 짝지어 같은 높이에 놓는다. */
export function splitRows(hunks: DiffHunk[], oldTotal?: number): SplitRow[] {
  const g = gaps(hunks, oldTotal);
  const rows: SplitRow[] = [];
  hunks.forEach((h, i) => {
    if (g.before[i] > 0) rows.push({ kind: "gap", hidden: g.before[i] });
    let k = 0;
    while (k < h.lines.length) {
      const l = h.lines[k];
      if (l.op === " ") {
        rows.push({ kind: "pair", left: l, right: l });
        k++;
        continue;
      }
      const removed: DiffLine[] = [];
      const added: DiffLine[] = [];
      while (k < h.lines.length && h.lines[k].op === "-") removed.push(h.lines[k++]);
      while (k < h.lines.length && h.lines[k].op === "+") added.push(h.lines[k++]);
      const n = Math.max(removed.length, added.length);
      for (let j = 0; j < n; j++) rows.push({ kind: "pair", left: removed[j] ?? null, right: added[j] ?? null });
    }
  });
  if (g.after > 0) rows.push({ kind: "gap", hidden: g.after });
  return rows;
}
