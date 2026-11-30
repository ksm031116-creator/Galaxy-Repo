"""검색 포트 (설계 §3.3 KeywordIndex·VectorIndex, §8). 점수는 매기지 않고 후보와 묶음 수만 준다.

`with uow:` 안에서 `uow.search_index`로 꺼낸다. 휴지통 자료는 모든 메서드가 뺀다.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class SearchFilters:
    category_id: int | None = None
    kind: str | None = None


@dataclass(frozen=True)
class IndexedChunk:
    chunk_id: int
    document_id: int
    ord: int
    text: str
    heading_path: str | None
    bigrams: tuple[str, ...] = ()


@dataclass(frozen=True)
class CategoryRef:
    id: int
    name: str
    color_index: int | None


@dataclass(frozen=True)
class DocumentCard:
    """검색 결과에 붙는 자료 정보(API 약속의 DocumentSummary 재료)."""

    id: int
    kind: str
    title: str | None
    original_name: str | None
    mime: str | None
    size_bytes: int | None
    status: str
    status_detail: str | None
    summary: str | None
    keywords: tuple[str, ...]
    partial_summary: bool
    category: CategoryRef | None
    uploaded_by_id: int | None
    uploaded_by_login: str | None
    created_at: datetime | None
    updated_at: datetime | None
    deleted_at: datetime | None = None
    extra: Mapping = field(default_factory=dict)


class SearchIndex(Protocol):
    def total_chunks(self) -> int: ...

    def document_frequencies(self, bigrams: Sequence[str]) -> dict[str, int]:
        """묶음마다 그 묶음을 가진 조각 수."""
        ...

    def keyword_candidates(
        self, weights: Mapping[str, float], filters: SearchFilters, limit: int
    ) -> list[IndexedChunk]:
        """묶음이 하나라도 겹치는 조각을 겹친 가중치 합이 큰 순으로 limit개까지."""
        ...

    def nearest_chunks(
        self, vector: Sequence[float], model: str | None, filters: SearchFilters, limit: int
    ) -> list[tuple[IndexedChunk, float]]:
        """현재 모델로 만든 숫자 가운데 가까운 조각과 코사인 유사도(가까운 순)."""
        ...

    def document_cards(self, document_ids: Sequence[int]) -> dict[int, DocumentCard]: ...

    def document_chunks(self, document_id: int, limit: int) -> list[IndexedChunk]:
        """한 자료의 본문 조각(ord 1부터) 앞에서 limit개. 휴지통 자료면 빈 목록."""
        ...


class QueryEmbedder(Protocol):
    """검색어를 숫자 목록으로. `model_name`이 있으면 그 모델의 숫자만 비교한다."""

    def embed_query(self, text: str) -> Sequence[float]: ...
