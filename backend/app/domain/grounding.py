"""답이 인용한 글 밖의 말을 얼마나 담았는지 재는 값 (버그 수정: 답에 바깥 지식이 섞임).

결정 사항:
- 답의 낱말에서 글자 두 개 묶음(bigram, 낱말 안에서만)을 뽑아, 근거 글(인용한 조각 전체 + 질문)에 없는
  묶음의 비율을 "근거 밖 비율"로 한다. 조사·어미 때문에 낱말이 달라져도 어간 묶음은 겹쳐서 말바꿈에 강하다.
- 한 글자 낱말은 묶음이 없어 세지 않는다. 숫자가 든 낱말은 통째로도 하나로 센다(없는 숫자를 잡으려고).
- 이 값은 한계가 있다: 근거 글에 이미 있는 낱말만 써서 지어낸 말은 못 잡는다. 지침(프롬프트)이 1차 방어이고
  이 값은 눈에 띄게 많이 덧붙인 경우만 거르는 값싼 2차 방어다.
표준 라이브러리만 쓴다(`bigrams.tokenize`만 재사용).
"""
from __future__ import annotations

from collections.abc import Iterable

from app.domain.bigrams import tokenize

UNGROUNDED_LIMIT = 0.40
MIN_UNGROUNDED_UNITS = 6  # 근거 밖 묶음이 이보다 적으면 비율이 높아도 그냥 둔다(짧은 답의 우연)
# 답을 쓰는 말투에서 흔한 어미·표지. 근거 글이 "~다"체여도 답이 "~습니다"체이면 근거 밖으로 세지 않는다.
STYLE_UNITS = frozenset({
    "습니", "니다", "합니", "입니", "있습", "됩니", "없습", "겠습", "문서", "자료", "나와", "따르", "설명", "내용",
    "있다", "없다", "한다", "된다", "이다", "하며", "하고", "라고", "다고", "에서", "으로", "에는", "에도", "이며",
    "그리", "하지", "때문", "위해", "대한", "관련", "경우", "또한", "다만", "이상", "그외", "합니다",
})


def _units(text: str) -> list[str]:
    out: list[str] = []
    for word in tokenize(text):
        out.extend(word[i : i + 2] for i in range(len(word) - 1))
        if any(ch.isdigit() for ch in word):
            out.append(word)
    return out


def _ungrounded(answer: str, sources: Iterable[str]) -> tuple[int, int]:
    known = set(_units(" ".join(sources))) | STYLE_UNITS
    units = _units(answer)
    return sum(1 for u in units if u not in known), len(units)


def ungrounded_ratio(answer: str, sources: Iterable[str]) -> float:
    """답의 묶음 중 근거 글에 없는 비율(0~1). 답에 셀 묶음이 없으면 0."""
    bad, total = _ungrounded(answer, sources)
    return bad / total if total else 0.0


def is_grounded(answer: str, sources: Iterable[str]) -> bool:
    bad, total = _ungrounded(answer, sources)
    return bad < MIN_UNGROUNDED_UNITS or bad / total <= UNGROUNDED_LIMIT
