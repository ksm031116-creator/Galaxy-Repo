"""관련 자료 규칙 (FR33). 문서 단위 숫자끼리의 코사인 유사도가 기준 이상인 쌍을 양쪽 모두에 보여 준다.

기준 점수는 모델(paraphrase-multilingual-MiniLM-L12-v2)에 대한 어림값이다. 코사인은 순서와 상관없이 같으므로
기준 이상인 쌍은 A 의 목록에도 B 의 목록에도 들어 있다. (목록 길이 제한 limit 에 걸리면 대칭이 깨질 수 있다.)
"""
from __future__ import annotations

import math

MIN_SCORE = 0.55
DEFAULT_LIMIT = 5
MAX_LIMIT = 50


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


def clamp_limit(limit: int | None) -> int:
    return min(max(limit or DEFAULT_LIMIT, 1), MAX_LIMIT)


def select_related(scores: dict[int, float], limit: int, min_score: float = MIN_SCORE) -> list[tuple[int, float]]:
    """(문서 번호, 점수) 를 점수 높은 순, 같으면 번호 순으로. 기준 미만은 뺀다."""
    kept = [(i, s) for i, s in scores.items() if s >= min_score]
    kept.sort(key=lambda t: (-t[1], t[0]))
    return [(i, round(s, 4)) for i, s in kept[:limit]]
