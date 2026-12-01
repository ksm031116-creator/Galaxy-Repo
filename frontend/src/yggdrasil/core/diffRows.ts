import type { DiffHunk, DiffLine } from "../../shared/api/types";

/** 한 줄 보기의 행 */
export type UnifiedRow = { kind: "line"; line: DiffLine } | { kind: "gap"; hidden: number };

/** 나란히 보기의 행: 왼쪽은 이전, 오른쪽은 이후 */
export type SplitRow =
  | { kind: "pair"; left: DiffLine | null; right: DiffLine | null }
  | { kind: "gap"; hidden: number };

/** hunk 사이(와 맨 앞)에 접힌 "그대로인 줄" 수를 센다. 맨 끝은 전체 줄 수를 모르므로 알 수 없다. */
function gapsBefore(hunks: DiffHunk[]): number[] {
  return hunks.map((h, i) => {
    if (i === 0) return Math.max(0, h.old_start - 1);
    const prev = hunks[i - 1];
    return Math.max(0, h.old_start - (prev.old_start + prev.old_lines));
  });
}

export function unifiedRows(hunks: DiffHunk[]): UnifiedRow[] {
  const gaps = gapsBefore(hunks);
  const rows: UnifiedRow[] = [];
  hunks.forEach((h, i) => {
    if (gaps[i] > 0) rows.push({ kind: "gap", hidden: gaps[i] });
    for (const line of h.lines) rows.push({ kind: "line", line });
  });
  return rows;
}

/** 연속한 지운 줄과 더한 줄을 위아래로 짝지어 같은 높이에 놓는다. */
export function splitRows(hunks: DiffHunk[]): SplitRow[] {
  const gaps = gapsBefore(hunks);
  const rows: SplitRow[] = [];
  hunks.forEach((h, i) => {
    if (gaps[i] > 0) rows.push({ kind: "gap", hidden: gaps[i] });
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
  return rows;
}

const CODE_EXT = /\.(py|js|jsx|ts|tsx|java|kt|c|h|cpp|cs|go|rs|rb|php|swift|sql|sh|ps1|json|ya?ml|toml|ini|xml|html|css|scss|ipynb)$/i;

/** 코드 자료로 볼 만한가: 본문 전체가 코드 블록(첫 줄이 ```)이거나 제목이 코드 파일 이름 */
export function looksLikeCode(title: string, hunks: DiffHunk[]): boolean {
  if (CODE_EXT.test(title)) return true;
  const first = hunks[0]?.lines.find((l) => l.new_no === 1 || l.old_no === 1);
  return !!first && first.text.trimStart().startsWith("```");
}
