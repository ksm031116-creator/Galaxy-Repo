"""별과 카테고리 중심의 자리 저장 포트 (설계 §3.3 LayoutStore). `with uow:` 안에서 `uow.layout`."""
from collections.abc import Mapping
from typing import Protocol

from app.domain.galaxy_layout import Point
from app.domain.relayout import PlacedCategory, StarInput


class LayoutStore(Protocol):
    def category_counts(self) -> dict[int, int]:
        """지우지도 합치지도 않은 카테고리 -> 휴지통 아닌 자료 수."""
        ...

    def category_parents(self) -> dict[int, int | None]:
        """지우지도 합치지도 않은 카테고리 -> 부모 번호(맨 위는 None)."""
        ...

    def uncategorized_id(self) -> int | None: ...

    def placed_stars(self) -> list[StarInput]:
        """자리를 이미 받은 모든 자료(휴지통 포함: 복구하면 다시 보인다)."""
        ...

    def next_layout_version(self) -> int: ...

    def apply(self, categories: Mapping[int, PlacedCategory], stars: Mapping[int, Point], layout_version: int) -> None:
        ...
