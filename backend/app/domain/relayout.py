""""다시 배치" 계산 (설계 §9.1-9). 같은 입력이면 항상 같은 결과다. 표준 라이브러리만 쓴다.

결정 사항(1단계를 단순하게):
- 살아 있는(지우지도 합치지도 않은) 카테고리를 번호 순으로 자리 1, 2, 3 ...에 다시 놓는다. "미분류"는 자리 0(원점).
  합쳐진 카테고리의 보조 중심은 없어진다(그 자료는 이미 흡수한 카테고리에 속한다).
- 카테고리 크기에 맞춰 넓힌다: 별 반지름 = 40 x max(1, sqrt(자료 수 / 25)), 자리 간격도 가장 큰 반지름에 맞춰 늘린다.
- 카테고리 안의 자리는 처음 놓을 때와 같은 고정 투영(galaxy_layout.star_position)을 쓴다.
  설계의 주성분 분석(RelayoutCalculator, numpy)은 1단계에서 하지 않는다(보고서에 적은 차이).
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.domain.category_path import child_center
from app.domain.galaxy_layout import DEFAULT_RADIUS, GOLDEN_ANGLE_DEG, SLOT_SPACING, Point, star_position

FULL_SIZE_DOCS = 25


@dataclass(frozen=True)
class PlacedCategory:
    category_id: int
    slot_index: int | None  # 미분류는 None(자리 0)
    center: Point
    radius: float


@dataclass(frozen=True)
class StarInput:
    document_id: int
    category_id: int | None
    embedding: Sequence[float] | None


def category_radius(document_count: int) -> float:
    return DEFAULT_RADIUS * max(1.0, math.sqrt(max(document_count, 0) / FULL_SIZE_DOCS))


def _center(slot: int, spacing: float) -> Point:
    angle = math.radians(slot * GOLDEN_ANGLE_DEG)
    r = spacing * math.sqrt(slot)
    return (r * math.cos(angle), 0.0, r * math.sin(angle))


def plan_categories(counts: Mapping[int, int], uncategorized_id: int | None,
                    parents: Mapping[int, int | None] | None = None) -> dict[int, PlacedCategory]:
    """counts: 살아 있는 카테고리 번호 -> 자료 수. parents: 번호 -> 부모 번호(없으면 모두 맨 위로 본다).

    자리 번호는 번호 순으로 모두에게 따로 준다. 맨 위 카테고리는 나선에 놓고, 하위 카테고리는 부모 중심 가까이에
    새 노드와 같은 방식(`category_path.child_center`)으로 놓는다. 부모가 살아 있지 않으면 맨 위로 본다.
    """
    parents = parents or {}
    radii = {cid: category_radius(n) for cid, n in counts.items()}
    widest = max(radii.values(), default=DEFAULT_RADIUS)
    spacing = SLOT_SPACING * max(1.0, widest / DEFAULT_RADIUS)

    def parent_of(cid: int) -> int | None:
        p = parents.get(cid)
        return p if p in counts and p != cid and p != uncategorized_id else None

    def depth_of(cid: int) -> int:
        d, seen = 1, {cid}
        while (p := parent_of(cid)) is not None and p not in seen:
            seen.add(p)
            cid, d = p, d + 1
        return d

    slots: dict[int, int] = {}
    for cid in sorted(counts):
        if cid != uncategorized_id:
            slots[cid] = len(slots) + 1
    placed: dict[int, PlacedCategory] = {}
    if uncategorized_id in counts:
        placed[uncategorized_id] = PlacedCategory(uncategorized_id, None, (0.0, 0.0, 0.0), radii[uncategorized_id])
    for cid in sorted(slots, key=lambda c: (depth_of(c), c)):  # 부모를 먼저 놓는다
        parent = parent_of(cid)
        if parent is None or parent not in placed:
            center = _center(slots[cid], spacing)
        else:
            center = child_center(placed[parent].center, slots[cid], depth_of(cid))
        placed[cid] = PlacedCategory(cid, slots[cid], center, radii[cid])
    return dict(sorted(placed.items()))


def plan_stars(stars: Sequence[StarInput], placed: Mapping[int, PlacedCategory],
               uncategorized_id: int | None) -> dict[int, Point]:
    """카테고리가 없거나 살아 있지 않은 자료는 미분류 자리에 놓는다."""
    fallback = placed.get(uncategorized_id) if uncategorized_id is not None else None
    out: dict[int, Point] = {}
    for s in stars:
        cat = placed.get(s.category_id) or fallback
        center, radius = (cat.center, cat.radius) if cat else ((0.0, 0.0, 0.0), DEFAULT_RADIUS)
        out[s.document_id] = star_position(center, s.document_id, s.embedding, radius)
    return out
