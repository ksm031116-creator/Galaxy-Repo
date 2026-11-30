"""Markdown 조각내기와 메타 조각 (설계서 §8.1).

결정 사항:
- 제목(`#`~`######`) 단위로 나누고 `heading_path`는 " > "로 이은 제목 경로다. 제목 줄 자체는 조각 글에 넣지 않는다.
- 조각 길이(겹침 포함)는 항상 `size` 이하다. 한 덩어리가 `size` 이하면 그대로 한 조각이고,
  넘으면 겹침 몫을 뺀 `size - overlap`까지 문단 -> 문장 -> 글자 순으로 채운다.
- 겹침은 같은 제목 안에서만 앞 조각 끝 `overlap`자를 다음 조각 앞에 붙인다.
- 겹침과 다음 조각 사이에는 공백 한 칸을 넣는다(가짜 낱말 방지). 그래도 조각은 `size` 이하다.
- 코드 울타리(``` 또는 ~~~) 안의 `#` 줄은 제목이 아니다.
- 제목만 있고 본문이 없는 구역도 `text`가 빈 조각 하나를 만든다(제목을 검색할 수 있게).
- 본문 조각의 ord는 1부터, 메타 조각은 0이다.
- **색인에는 `Chunk.text`가 아니라 `Chunk.index_text`(제목 경로 + 본문)를 쓴다.** 두 글자 묶음(bigram)과
  낱말 통째 일치 보너스 모두 `index_text`로 계산해야 제목이 검색된다. `text`는 화면에 보일 원문 조각이다.
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_SIZE = 300
DEFAULT_OVERLAP = 60

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*)$")  # 되돌아가지 않는 모양. 닫는 #은 파이썬 코드로 뗀다.
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_PARA_SPLIT = re.compile(r"\n\s*\n")
_SENTENCE_END = re.compile(r"(?<=[.!?。！？])\s+|(?<=다\.)\s+|\n")


@dataclass(frozen=True)
class Chunk:
    ord: int
    heading_path: str
    text: str

    @property
    def index_text(self) -> str:
        """색인(bigram·낱말 일치)에 쓸 글: 제목 경로 + 본문."""
        return "\n".join(p for p in (self.heading_path, self.text) if p)


def _parse_heading(line: str) -> tuple[int, str] | None:
    m = _HEADING.match(line)
    if not m:
        return None
    title = m.group(2).strip()
    stripped = title.rstrip("#")
    # 닫는 # 줄은 앞에 공백이 있을 때만 뗀다(`# C#`의 #은 제목의 일부).
    if stripped != title and (not stripped or stripped[-1] in " \t"):
        title = stripped.rstrip()
    return len(m.group(1)), title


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
    limit = max(1, size - overlap - (1 if overlap else 0))  # 겹침이 있으면 이음 공백 한 칸 몫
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
        tail = prev[-overlap:].lstrip()
        room = size - 1 - len(piece)
        tail = tail[-room:].lstrip() if room > 0 else ""
        result.append(f"{tail} {piece}" if tail else piece)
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
    fence: str | None = None  # 열린 코드 울타리의 문자열
    for line in markdown.splitlines():
        fm = _FENCE.match(line)
        if fence is not None:
            if fm and fm.group(1)[0] == fence[0] and len(fm.group(1)) >= len(fence) and not line.strip().strip(fence[0]):
                fence = None
            buf.append(line)
            continue
        if fm:
            fence = fm.group(1)
            buf.append(line)
            continue
        heading = _parse_heading(line)
        if heading:
            sections.append((path, buf))
            buf = []
            level, title = heading
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            path = " > ".join(t for _, t in stack if t)
        else:
            buf.append(line)
    sections.append((path, buf))

    chunks: list[Chunk] = []
    for heading_path, lines in sections:
        packed = _pack("\n".join(lines), size, overlap)
        if not packed and heading_path:
            packed = [""]  # 제목만 있는 구역도 제목으로 찾을 수 있게
        for text in packed:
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
