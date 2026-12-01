""""다시 배치" 계산 (설계 §9.1-9, 10). 같은 입력이면 항상 같은 결과다. 표준 라이브러리만 쓴다.

결정 사항:
- 살아 있는(지우지도 합치지도 않은) 카테고리를 번호 순으로 자리 1, 2, 3 ...에 다시 놓는다. "미분류"는 자리 0(원점).
  합쳐진 카테고리의 보조 중심은 없어진다(그 자료는 이미 흡수한 카테고리에 속한다).
- 중심은 나무 구조대로 놓는다(계층 배치, `galaxy_hierarchy`): 아래 묶음은 부모 묶음 안에, 형제 묶음은 겹치지 않는다.
  별 원 반지름은 깊이와 자료 수로 정한다(`star_radius`).
- 카테고리 안의 자리는 처음 놓을 때와 같은 고정 투영(galaxy_layout.star_position)을 쓴다.
  설계의 주성분 분석(RelayoutCalculator, numpy)은 1단계에서 하지 않는다(보고서에 적은 차이).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.domain.galaxy_hierarchy import MAX_UNIT_OFFSET, plan_hierarchy, star_radius
from app.domain.galaxy_layout import DEFAULT_RADIUS, Point, star_position


@dataclass(frozen=True)
class PlacedCategory:
    category_id: int
    slot_index: int | None  # 미분류는 None(자리 0)
    center: Point
    radius: float  # 별 원 반지름
    extent: float = 0.0  # 아래 카테고리까지 감싸는 묶음 반지름


@dataclass(frozen=True)
class StarInput:
    document_id: int
    category_id: int | None
    embedding: Sequence[float] | None


def plan_categories(counts: Mapping[int, int], uncategorized_id: int | None,
                    parents: Mapping[int, int | None] | None = None) -> dict[int, PlacedCategory]:
    """counts: 살아 있는 카테고리 번호 -> 바로 든 자료 수. parents: 번호 -> 부모 번호(없으면 모두 맨 위로 본다).

    자리 번호는 번호 순으로 모두에게 따로 준다. 부모가 살아 있지 않으면 맨 위로 본다.
    """
    plan = plan_hierarchy(counts, uncategorized_id, parents)
    placed: dict[int, PlacedCategory] = {}
    if uncategorized_id in counts:
        r = plan.core[None]
        placed[uncategorized_id] = PlacedCategory(uncategorized_id, None, (0.0, 0.0, 0.0), r, r)
    for slot, cid in enumerate(sorted(plan.depth), start=1):
        placed[cid] = PlacedCategory(cid, slot, plan.center[cid], star_radius(counts[cid], plan.depth[cid]),
                                     plan.extent[cid])
    return dict(sorted(placed.items()))


def plan_stars(stars: Sequence[StarInput], placed: Mapping[int, PlacedCategory],
               uncategorized_id: int | None) -> dict[int, Point]:
    """카테고리가 없거나 살아 있지 않은 자료는 미분류 자리에 놓는다. 별은 별 원(radius) 안에 든다."""
    fallback = placed.get(uncategorized_id) if uncategorized_id is not None else None
    out: dict[int, Point] = {}
    for s in stars:
        cat = placed.get(s.category_id) or fallback
        center, radius = (cat.center, cat.radius) if cat else ((0.0, 0.0, 0.0), DEFAULT_RADIUS)
        out[s.document_id] = star_position(center, s.document_id, s.embedding, radius / MAX_UNIT_OFFSET)
    return out
