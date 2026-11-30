"""한국어 친화 두 글자 묶음(bigram)과 키워드 점수 함수 (설계서 §8.2).

결정 사항(설계가 비워 둔 부분):
- 정리: NFKC, 소문자, 글자·숫자·결합 문자(L·N·M)가 아닌 문자(문장부호·기호)는 공백으로 바꾼다.
- 경계 표시는 ``BOUNDARY``("␣", U+2423).
- 저장용(`text_bigrams`)은 낱말마다 앞뒤에 경계를 붙여 끊는다. 한 글자 낱말은 ``␣법``, ``법␣`` 둘.
- 검색어용(`query_bigrams`)은 한 글자 낱말이면 ``␣법`` 하나만 만든다.
- 점수 = (맞은 묶음 idf 합) / (검색어 묶음 idf 합) + 낱말 통째 일치 보너스.
  보너스 = 0.1 x (본문에 통째로 있는 검색어 낱말 비율). 그래서 최대 1.1이다.
- idf = ln(1 + (N - df + 0.5) / (df + 0.5)), df는 [0, N]로 잘라 항상 양수다.
- 묶음 목록은 중복 없이 처음 나온 순서를 지킨다.
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Collection, Mapping

BOUNDARY = "␣"
WHOLE_WORD_BONUS = 0.1


def normalize_text(text: str) -> str:
    """NFKC, 소문자, 문장부호 제거(공백으로), 공백 정리."""
    folded = unicodedata.normalize("NFKC", text).lower()
    cleaned = "".join(ch if (unicodedata.category(ch)[0] in "LNM" or ch.isspace()) else " " for ch in folded)
    return " ".join(cleaned.split())


def tokenize(text: str) -> list[str]:
    """정리한 뒤 띄어쓰기로 나눈 낱말 목록."""
    normalized = normalize_text(text)
    return normalized.split(" ") if normalized else []


def _pairs(padded: str) -> list[str]:
    return [padded[i : i + 2] for i in range(len(padded) - 1)]


def _dedup(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def text_bigrams(text: str) -> list[str]:
    """저장할 글의 묶음 목록(중복 없음)."""
    grams: list[str] = []
    for word in tokenize(text):
        grams.extend(_pairs(f"{BOUNDARY}{word}{BOUNDARY}"))
    return _dedup(grams)


def query_bigrams(query: str) -> list[str]:
    """검색어의 묶음 목록. 한 글자 낱말은 '그 글자로 시작하는 낱말'만 찾는다."""
    grams: list[str] = []
    for word in tokenize(query):
        if len(word) == 1:
            grams.append(f"{BOUNDARY}{word}")
        else:
            grams.extend(_pairs(f"{BOUNDARY}{word}{BOUNDARY}"))
    return _dedup(grams)


def bigram_idf(df: int, total_chunks: int) -> float:
    """드문 묶음일수록 큰 가중치."""
    n = max(total_chunks, 0)
    d = min(max(df, 0), n)
    return math.log(1.0 + (n - d + 0.5) / (d + 0.5))


def keyword_score(
    query: str,
    chunk_text: str,
    chunk_bigrams: Collection[str],
    doc_freq: Mapping[str, int],
    total_chunks: int,
) -> float:
    """조각 하나의 키워드 점수. 진짜/가짜 어댑터가 모두 이 함수를 쓴다.

    doc_freq: 묶음 -> 그 묶음을 가진 조각 수(없으면 0). total_chunks: 전체 조각 수.
    """
    q_grams = query_bigrams(query)
    if not q_grams:
        return 0.0
    have = chunk_bigrams if isinstance(chunk_bigrams, (set, frozenset)) else set(chunk_bigrams)
    weights = {g: bigram_idf(doc_freq.get(g, 0), total_chunks) for g in q_grams}
    total = sum(weights.values())
    matched = sum(w for g, w in weights.items() if g in have)
    if total <= 0.0 or matched <= 0.0:
        return 0.0
    base = matched / total
    q_words = set(tokenize(query))
    chunk_words = set(tokenize(chunk_text))
    whole = len(q_words & chunk_words) / len(q_words)
    return base + WHOLE_WORD_BONUS * whole
