"""다단계 카테고리 경로 풀이와 자리 계산 (FR12, 설계 §9.1). 표준 라이브러리만 쓴다.

결정 사항:
- 이름 비교 키: 모든 공백을 지우고 대소문자를 무시한다(`브랜드 사례` == `브랜드사례`, `Brand` == `brand`). 같은 부모 안에서만 견준다.
- 경로가 최대 깊이보다 길면 앞에서 최대 깊이까지만 쓴다. 이름 하나가 못 쓸 글자(너무 길거나 비었음)면 거기서 끊는다.
- "미분류"(보호된 카테고리) 아래에는 하위 카테고리를 만들지 않는다.
- 자식 카테고리의 중심: 부모 중심에서 자리 번호로 정한 방향(황금각)과 깊이에 따른 거리만큼 떨어진 곳. 한 번 정해 저장한다.
- 자식의 색은 부모의 색(= 맨 위 조상의 색)을 그대로 쓴다.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.domain.ai_output import sanitize_category_name
from app.domain.galaxy_layout import GOLDEN_ANGLE_DEG, Point

MAX_DEPTH_LIMIT = 4
DEFAULT_MAX_DEPTH = 4
CHILD_DISTANCE = 70.0
CHILD_DISTANCE_DECAY = 0.8


def name_key(name: str) -> str:
    return "".join(name.split()).casefold()


def clamp_max_depth(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return DEFAULT_MAX_DEPTH
    return max(1, min(MAX_DEPTH_LIMIT, value))


def clean_path(raw: object, max_depth: int) -> tuple[str, ...]:
    """AI가 준 이름 목록을 다듬는다. 못 쓸 이름에서 끊고, 최대 깊이로 자른다."""
    if not isinstance(raw, list):
        return ()
    out: list[str] = []
    for item in raw[:max_depth]:
        name = sanitize_category_name(item)
        if name is None:
            break
        out.append(name)
    return tuple(out)


@dataclass(frozen=True)
class PathResolution:
    parent_id: int | None  # 이미 있는 가장 깊은 노드(없으면 None = 맨 위에서 시작)
    to_create: tuple[str, ...]  # 그 아래에 차례로 만들 이름

    @property
    def is_existing(self) -> bool:
        return not self.to_create and self.parent_id is not None


def resolve_path(path: Sequence[str], nodes: Iterable[tuple[int, int | None, str]],
                 protected_ids: Iterable[int] = ()) -> PathResolution:
    """nodes: (번호, 부모 번호, 이름). 있는 노드는 다시 쓰고 없는 것부터 만들 이름을 돌려준다."""
    protected = set(protected_ids)
    children: dict[tuple[int | None, str], int] = {}
    for cid, parent, name in nodes:
        children.setdefault((parent, name_key(name)), cid)
    parent_id: int | None = None
    for i, name in enumerate(path):
        found = children.get((parent_id, name_key(name)))
        if found is None:
            return PathResolution(parent_id, tuple(path[i:]))
        parent_id = found
        if found in protected:
            return PathResolution(found, ())
    return PathResolution(parent_id, ())


def child_center(parent_center: Point, slot_index: int, depth: int) -> Point:
    """부모 중심 가까이, 자리 번호로 방향을 정하는 자식 중심. 깊을수록 가깝다."""
    angle = math.radians(slot_index * GOLDEN_ANGLE_DEG)
    r = CHILD_DISTANCE * CHILD_DISTANCE_DECAY ** max(depth - 2, 0)
    return (parent_center[0] + r * math.cos(angle), parent_center[1], parent_center[2] + r * math.sin(angle))
