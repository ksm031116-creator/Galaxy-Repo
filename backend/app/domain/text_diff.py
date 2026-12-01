"""줄 단위 차이 보기 (FR102). 표준 라이브러리 difflib 만 쓴다.

모양은 API_CONTRACT 의 Diff.body 와 같다: hunks(바뀐 곳 앞뒤 3줄), 줄마다 op(" " | "-" | "+")와 옛/새 줄 번호.
줄 번호는 1부터. 한쪽 줄 수가 0 인 묶음의 시작 번호는 git 처럼 바로 앞 줄 번호(맨 앞이면 0)다.
"""
from __future__ import annotations

from difflib import SequenceMatcher

CONTEXT_LINES = 3
MAX_LINES = 5000


def split_lines(text: str) -> list[str]:
    """끝 줄바꿈 하나는 줄을 더 만들지 않는다. 빈 글은 줄이 없다."""
    if not text:
        return []
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def _prepare(old: str, new: str) -> tuple[list[str], list[str], bool]:
    a, b = split_lines(old), split_lines(new)
    truncated = len(a) > MAX_LINES or len(b) > MAX_LINES
    return a[:MAX_LINES], b[:MAX_LINES], truncated


def count_changes(old: str, new: str) -> tuple[int, int]:
    """(더해진 줄 수, 지워진 줄 수)"""
    a, b, _ = _prepare(old, new)
    added = removed = 0
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            removed += i2 - i1
            added += j2 - j1
    return added, removed


def body_diff(old: str | None, new: str | None, *, first: bool = False) -> dict:
    """old/new 가 None 이면 비교할 글이 없는 것이다. 처음 넣은 변경(first)은 old 가 없어도 전체가 더해진 줄로 온다."""
    if new is None or (old is None and not first):
        return {"comparable": False, "added": 0, "removed": 0, "truncated": False, "old_total_lines": 0,
                "new_total_lines": 0, "hunks": []}
    a, b, truncated = _prepare(old or "", new)
    old_total, new_total = len(split_lines(old or "")), len(split_lines(new))
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    added = removed = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            removed += i2 - i1
            added += j2 - j1
    hunks = []
    for group in matcher.get_grouped_opcodes(CONTEXT_LINES):
        lines: list[dict] = []
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                lines += [{"op": " ", "old_no": i + 1, "new_no": j + 1, "text": a[i]}
                          for i, j in zip(range(i1, i2), range(j1, j2))]
                continue
            lines += [{"op": "-", "old_no": i + 1, "new_no": None, "text": a[i]} for i in range(i1, i2)]
            lines += [{"op": "+", "old_no": None, "new_no": j + 1, "text": b[j]} for j in range(j1, j2)]
        old_lines = sum(1 for x in lines if x["old_no"] is not None)
        new_lines = sum(1 for x in lines if x["new_no"] is not None)
        old_start = group[0][1] + (1 if old_lines else 0)
        new_start = group[0][3] + (1 if new_lines else 0)
        hunks.append({"old_start": old_start, "old_lines": old_lines, "new_start": new_start,
                      "new_lines": new_lines, "lines": lines})
    return {"comparable": True, "added": added, "removed": removed, "truncated": truncated,
            "old_total_lines": old_total, "new_total_lines": new_total, "hunks": hunks}
