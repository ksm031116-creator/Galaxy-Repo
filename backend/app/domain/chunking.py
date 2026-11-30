"""Markdown 조각내기와 메타 조각 (설계서 §8.1).

결정 사항:
- 제목(`#`~`######`) 단위로 나누고 `heading_path`는 " > "로 이은 제목 경로다. 제목 줄 자체는 조각 글에 넣지 않는다.
- 조각 길이(겹침 포함)는 항상 `size` 이하다. 한 덩어리가 `size` 이하면 그대로 한 조각이고,
  넘으면 겹침 몫을 뺀 `size - overlap`까지 문단 -> 문장 -> 글자 순으로 채운다.
- 겹침은 같은 제목 안에서만 앞 조각 끝 `overlap`자를 다음 조각 앞에 붙인다.
- 본문 조각의 ord는 1부터, 메타 조각은 0이다.
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_SIZE = 300
DEFAULT_OVERLAP = 60

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_PARA_SPLIT = re.compile(r"\n\s*\n")
_SENTENCE_END = re.compile(r"(?<=[.!?。！？])\s+|(?<=다\.)\s+|\n")


@dataclass(frozen=True)
class Chunk:
    ord: int
    heading_path: str
    text: str


def _split_sentences(paragraph: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(paragraph) if s and s.strip()]


def _hard_split(text: str, limit: int) -> list[str]:
    return [text[i : i + limit] for i in range(0, len(text), limit)]


def _units(section: str, limit: int) -> list[tuple[str, str]]:
    """(조각 글, 앞 단위와 잇는 구분자) 목록. 각 글은 limit 이하."""
    out: list[tuple[str, str]] = []
    for para in _PARA_SPLIT.split(section):
        para = para.strip()
        if not para:
            continue
        if len(para) <= limit:
            out.append((para, "\n\n"))
            continue
        first = True
        for sent in _split_sentences(para):
            sent = sent.strip()
            pieces = [sent] if len(sent) <= limit else _hard_split(sent, limit)
            for p in pieces:
                out.append((p, "\n\n" if first else " "))
                first = False
    return out


def _pack(section: str, size: int, overlap: int) -> list[str]:
    section = section.strip()
    if not section:
        return []
    if len(section) <= size:
        return [section]
    limit = size - overlap
    pieces: list[str] = []
    cur = ""
    for text, sep in _units(section, limit):
        if not cur:
            cur = text
        elif len(cur) + len(sep) + len(text) <= limit:
            cur += sep + text
        else:
            pieces.append(cur)
            cur = text
    if cur:
        pieces.append(cur)
    if overlap == 0:
        return pieces
    result = [pieces[0]]
    for prev, piece in zip(pieces, pieces[1:]):
        result.append(prev[-overlap:].lstrip() + piece)
    return result


def chunk_markdown(markdown: str, size: int = DEFAULT_SIZE, overlap: int = DEFAULT_OVERLAP) -> list[Chunk]:
    """Markdown을 본문 조각(ord 1부터)으로 나눈다."""
    if size <= 0:
        raise ValueError("size must be positive")
    if overlap < 0 or overlap >= size:
        raise ValueError("overlap must be in [0, size)")

    sections: list[tuple[str, list[str]]] = []
    stack: list[tuple[int, str]] = []
    path = ""
    buf: list[str] = []
    for line in markdown.splitlines():
        m = _HEADING.match(line)
        if m:
            sections.append((path, buf))
            buf = []
            level = len(m.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, m.group(2)))
            path = " > ".join(t for _, t in stack if t)
        else:
            buf.append(line)
    sections.append((path, buf))

    chunks: list[Chunk] = []
    for heading_path, lines in sections:
        for text in _pack("\n".join(lines), size, overlap):
            chunks.append(Chunk(ord=len(chunks) + 1, heading_path=heading_path, text=text))
    return chunks


def build_meta_chunk(
    file_name: str,
    title: str | None,
    summary: str | None,
    keywords: list[str] | None,
) -> Chunk:
    """ord 0 메타 조각: 파일 이름 + 제목 + 요약 + 핵심 단어(빈 항목은 건너뜀)."""
    parts = [
        (file_name or "").strip(),
        (title or "").strip(),
        (summary or "").strip(),
        ", ".join(k.strip() for k in (keywords or []) if k and k.strip()),
    ]
    return Chunk(ord=0, heading_path="", text="\n".join(p for p in parts if p))
