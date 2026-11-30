"""느슨한 인용 검사 (설계서 §5.2 9번).

결정 사항:
- 비교용 정리: NFKC 후 공백(Z*, 제어 문자)과 문장부호(P*)를 모두 지운다. 대소문자는 그대로 둔다.
- 인용 길이: 최대 300자는 모델이 낸 글을 앞뒤 공백만 뗀 길이로, 최소 10자는 정리한 뒤의 길이로 잰다.
- 정리한 인용이 비어 있으면 실패. 보내지 않은 조각을 가리키면 실패.
- 통과한 인용만 입력 순서대로 남긴다. 하나도 없으면 빈 목록(호출자가 "찾지 못했다"로 바꾼다).
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass

MIN_QUOTE_LEN = 10
MAX_QUOTE_LEN = 300


@dataclass(frozen=True)
class Citation:
    chunk_id: Hashable
    quote: str


def normalize_for_match(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text)
    return "".join(
        ch for ch in folded if unicodedata.category(ch)[0] not in ("Z", "C", "P")
    )


def is_valid_quote(quote: str, chunk_text: str) -> bool:
    if len(quote.strip()) > MAX_QUOTE_LEN:
        return False
    needle = normalize_for_match(quote)
    if len(needle) < MIN_QUOTE_LEN:  # 문장부호·공백을 뺀 뒤에도 최소 길이를 채워야 한다
        return False
    return needle in normalize_for_match(chunk_text)


def filter_valid_citations(
    citations: Sequence[Citation], sent_chunks: Mapping[Hashable, str]
) -> list[Citation]:
    """보낸 조각에 실제로 있는 인용만 남긴다."""
    return [
        c for c in citations if c.chunk_id in sent_chunks and is_valid_quote(c.quote, sent_chunks[c.chunk_id])
    ]
