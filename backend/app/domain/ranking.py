"""순위 합치기(RRF)와 자료 단위 묶기 (설계서 §8.4).

결정 사항:
- RRF 점수 = 순위표마다 1 / (k + 등수), 등수는 1부터, k=60. 한 순위표 안의 중복은 첫 등장만 센다.
- 동점은 처음 나타난 순서를 지킨다.
- `group_by_document`는 같은 `chunk_id`를 한 번만 센다(첫 등장).
- 자료 점수 = 가장 높은 조각 점수 + 0.1 x (나머지 조각 점수 합).
- 자료 안 최고 조각 동점이면 ord가 작은 쪽, 자료끼리 동점이면 입력에서 먼저 나온 자료.
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

RRF_K = 60
MULTI_HIT_BONUS = 0.1


@dataclass(frozen=True)
class ChunkRef:
    chunk_id: Hashable
    document_id: Hashable
    ord: int
    text: str


@dataclass(frozen=True)
class DocumentResult:
    document_id: Hashable
    score: float
    best_chunk_id: Hashable
    best_ord: int
    best_text: str
    best_is_meta: bool  # True면 화면은 일치한 부분 대신 요약을 보여 준다
    hit_count: int


def rrf_fuse(rankings: Sequence[Sequence[Hashable]], k: int = RRF_K) -> list[tuple[Hashable, float]]:
    """순위표들을 합쳐 (id, 점수) 목록을 점수 내림차순으로 돌려준다."""
    scores: dict[Hashable, float] = {}
    for ranking in rankings:
        seen: set[Hashable] = set()
        rank = 0
        for item in ranking:
            if item in seen:
                continue
            seen.add(item)
            rank += 1
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    # dict는 삽입 순서를 지키고 sorted는 안정 정렬이라 동점은 먼저 나온 순서다.
    return sorted(scores.items(), key=lambda kv: -kv[1])


def group_by_document(
    scored: Sequence[tuple[ChunkRef, float]], limit: int = 20
) -> list[DocumentResult]:
    """조각 점수를 자료 단위로 모아 위 `limit`건을 돌려준다."""
    if limit <= 0:
        return []
    groups: dict[Hashable, list[tuple[ChunkRef, float]]] = {}
    seen: set[Hashable] = set()
    for ref, score in scored:
        if ref.chunk_id in seen:  # 같은 조각은 한 번만 센다(첫 등장)
            continue
        seen.add(ref.chunk_id)
        groups.setdefault(ref.document_id, []).append((ref, score))
    results: list[DocumentResult] = []
    for doc_id, items in groups.items():
        best_ref, best_score = min(items, key=lambda it: (-it[1], it[0].ord))
        others = sum(s for r, s in items if r.chunk_id != best_ref.chunk_id) if len(items) > 1 else 0.0
        results.append(
            DocumentResult(
                document_id=doc_id,
                score=best_score + MULTI_HIT_BONUS * others,
                best_chunk_id=best_ref.chunk_id,
                best_ord=best_ref.ord,
                best_text=best_ref.text,
                best_is_meta=best_ref.ord == 0,
                hit_count=len(items),
            )
        )
    results.sort(key=lambda r: -r.score)
    return results[:limit]


def fuse_and_group(
    keyword_hits: Sequence[ChunkRef],
    semantic_hits: Sequence[ChunkRef],
    limit: int = 20,
    k: int = RRF_K,
) -> list[DocumentResult]:
    """키워드·뜻 순위표(조각, 점수 순)를 합쳐 자료 결과로 만든다."""
    by_id: dict[Hashable, ChunkRef] = {}
    for ref in (*keyword_hits, *semantic_hits):
        by_id.setdefault(ref.chunk_id, ref)
    fused = rrf_fuse([[r.chunk_id for r in keyword_hits], [r.chunk_id for r in semantic_hits]], k)
    return group_by_document([(by_id[cid], score) for cid, score in fused], limit)
