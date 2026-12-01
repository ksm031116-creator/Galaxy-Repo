"""계층 배치 (FR118, 설계 §9.1-10). 같은 입력이면 항상 같은 결과다. 표준 라이브러리만 쓴다.

카테고리를 누르면 그 안으로 확대해 들어가야 하므로, 한 카테고리의 아래 전체가 부모 묶음 안에 모여 있어야 한다.

- 별 원 반지름 = max(16 x 0.75^(깊이-1), 5 x sqrt(바로 든 자료 수)). 자료 하나가 차지하는 넓이가 일정하다.
- 묶음 반지름(extent)은 아래에서 위로: 자기 별 원과, 그 둘레에 놓은 아래 묶음 전부를 감싸는 반지름.
- 놓는 규칙(`pack_offsets`): 부모 별 원을 원점에 두고, 형제 묶음(반지름 + 간격/2)을 번호 순으로 D3 `packSiblings`의
  앞줄(front-chain) 방법으로 빈틈없이 붙여 놓는다. 앞줄의 원과 겹치지 않음을 확인하며 놓으므로 형제 묶음끼리, 그리고 부모의
  별 원과 간격 이상 떨어진다. 앞의 원 자리는 뒤에 원이 붙어도 바뀌지 않는다(번호가 가장 큰 새 카테고리는 다음 자리).
- 간격 = 24 x 0.5^(깊이-1). 단계가 내려갈수록 줄어든다.
- 맨 위 카테고리의 "부모"는 원점이고, 그 별 원은 "미분류"의 별 원이다.
- 중심은 모두 y = 0 평면 위다(원반 모양 은하). 별은 별 원 안에 고정 투영으로 놓인다(galaxy_layout.star_position).
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.domain.galaxy_layout import FLATTEN, Point

STAR_DENSITY = 5.0
MIN_STAR_RADIUS = 16.0
MIN_STAR_DECAY = 0.75
GAP = 24.0
GAP_DECAY = 0.5
# star_position 의 한 별 자리 = 중심 + 퍼짐 x (a, 0.25b, c), a·b·c 는 (-1, 1). 별이 별 원 안에 들도록 퍼짐을 이만큼 줄인다.
MAX_UNIT_OFFSET = math.sqrt(2.0 + FLATTEN * FLATTEN)

Offset = tuple[float, float]  # (x, z)


def star_radius(document_count: int, depth: int) -> float:
    """카테고리 안의 별이 퍼지는 원의 반지름. depth: 맨 위 = 1."""
    floor = MIN_STAR_RADIUS * MIN_STAR_DECAY ** max(depth - 1, 0)
    return max(floor, STAR_DENSITY * math.sqrt(max(document_count, 0)))


def star_spread(document_count: int, depth: int) -> float:
    """star_position 에 넘길 퍼짐. 모든 별이 반지름 star_radius 의 공 안에 든다."""
    return star_radius(document_count, depth) / MAX_UNIT_OFFSET


def gap_at(depth: int) -> float:
    """깊이 depth 의 형제 묶음 사이 간격."""
    return GAP * GAP_DECAY ** max(depth - 1, 0)


def pack_offsets(core: float, radii: Sequence[float], gap: float) -> list[Offset]:
    """반지름 core 의 원(원점) 둘레에 radii(순서대로)의 원을 빈틈없이 놓은 중심 (x, z) 목록. 원끼리 gap 이상 떨어진다.

    D3 `packSiblings` 의 앞줄(front-chain) 방법이다(Wang et al. 2006): 새 원은 앞줄의 두 원에 맞닿게 놓고,
    앞줄의 다른 원과 겹치면 앞줄을 줄여 다시 놓는다. 앞의 원 자리는 뒤에 원이 더 붙어도 바뀌지 않는다
    (새 카테고리는 다음 자리). D3 와 달리 원점(core)을 옮기지 않는다.
    """
    pad = gap / 2.0
    circles = [[0.0, 0.0, max(core, 0.0) + pad]] + [[0.0, 0.0, max(r, 0.0) + pad] for r in radii]
    n = len(circles)
    if n >= 2:
        circles[1][0] = circles[0][2] + circles[1][2]
    if n >= 3:
        _place(circles[1], circles[0], circles[2])
        nxt, prv = {0: 1, 1: 2, 2: 0}, {1: 0, 2: 1, 0: 2}  # 앞줄(원형 연결 목록): a=0 -> b=1 -> c=2 -> a
        a, b = 0, 1
        i = 3
        while i < n:
            c = i
            _place(circles[a], circles[b], circles[c])
            j, k = nxt[b], prv[a]
            sj, sk = circles[b][2], circles[a][2]
            hit = False
            while True:
                if sj <= sk:
                    if _intersects(circles[j], circles[c]):
                        b = j
                        nxt[a], prv[b] = b, a
                        hit = True
                        break
                    sj += circles[j][2]
                    j = nxt[j]
                else:
                    if _intersects(circles[k], circles[c]):
                        a = k
                        nxt[a], prv[b] = b, a
                        hit = True
                        break
                    sk += circles[k][2]
                    k = prv[k]
                if j == nxt[k]:
                    break
            if hit:
                continue
            prv[c], nxt[c] = a, b
            nxt[a] = c
            prv[b] = c
            b = c
            best, best_score = a, _score(circles, a, nxt)
            node = nxt[c]
            while node != b:
                sc = _score(circles, node, nxt)
                if sc < best_score:
                    best, best_score = node, sc
                node = nxt[node]
            a = best
            b = nxt[a]
            i += 1
    return [(c[0], c[1]) for c in circles[1:]]


def _place(b: list[float], a: list[float], c: list[float]) -> None:
    """c 를 a, b 둘 다에 맞닿게 놓는다(D3 place)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    if d2:
        a2 = (a[2] + c[2]) ** 2
        b2 = (b[2] + c[2]) ** 2
        if a2 > b2:
            x = (d2 + b2 - a2) / (2 * d2)
            y = math.sqrt(max(0.0, b2 / d2 - x * x))
            c[0], c[1] = b[0] - x * dx - y * dy, b[1] - x * dy + y * dx
        else:
            x = (d2 + a2 - b2) / (2 * d2)
            y = math.sqrt(max(0.0, a2 / d2 - x * x))
            c[0], c[1] = a[0] + x * dx - y * dy, a[1] + x * dy + y * dx
    else:
        c[0], c[1] = a[0] + c[2], a[1]


def _intersects(a: list[float], b: list[float]) -> bool:
    dr = a[2] + b[2] - 1e-6
    dx, dy = b[0] - a[0], b[1] - a[1]
    return dr > 0 and dr * dr > dx * dx + dy * dy


def _score(circles: list[list[float]], node: int, nxt: dict[int, int]) -> float:
    a, b = circles[node], circles[nxt[node]]
    ab = a[2] + b[2]
    dx = (a[0] * b[2] + b[0] * a[2]) / ab
    dy = (a[1] * b[2] + b[1] * a[2]) / ab
    return dx * dx + dy * dy


@dataclass(frozen=True)
class HierarchyPlan:
    depth: Mapping[int, int]
    children: Mapping[int | None, tuple[int, ...]]  # None = 맨 위(원점)
    core: Mapping[int | None, float]  # 별 원 반지름. None = 원점의 별 원(미분류)
    extent: Mapping[int, float]
    center: Mapping[int, Point]


def plan_hierarchy(counts: Mapping[int, int], uncategorized_id: int | None,
                   parents: Mapping[int, int | None] | None = None) -> HierarchyPlan:
    """counts: 살아 있는 카테고리 -> 바로 든 자료 수. parents: 번호 -> 부모 번호.

    부모가 살아 있지 않거나, 미분류이거나, 순환이면 맨 위로 본다. "미분류"는 원점에 있고 형제가 아니다.
    """
    parents = parents or {}
    ids = sorted(cid for cid in counts if cid != uncategorized_id)

    def parent_of(cid: int) -> int | None:
        p = parents.get(cid)
        return p if p in counts and p != cid and p != uncategorized_id else None

    kids: dict[int | None, list[int]] = {}
    for cid in ids:
        kids.setdefault(parent_of(cid), []).append(cid)
    # 맨 위에서 내려가며 깊이를 매긴다. 닿지 못한 것(순환)은 번호 순으로 맨 위가 된다.
    depth: dict[int, int] = {}
    children: dict[int | None, tuple[int, ...]] = {None: ()}
    order: list[int] = []

    def walk(roots: list[int], d: int) -> None:
        stack = [(cid, d) for cid in reversed(roots)]
        while stack:
            cid, dd = stack.pop()
            if cid in depth:
                continue
            depth[cid] = dd
            order.append(cid)
            mine = [k for k in kids.get(cid, []) if k not in depth]
            children[cid] = tuple(mine)
            stack.extend((k, dd + 1) for k in reversed(mine))

    tops = list(kids.get(None, []))
    walk(tops, 1)
    for cid in ids:
        if cid not in depth:
            tops.append(cid)
            walk([cid], 1)
    children[None] = tuple(sorted(tops))

    core: dict[int | None, float] = {
        None: star_radius(counts[uncategorized_id], 1) if uncategorized_id in counts else 0.0}
    extent: dict[int, float] = {}
    offsets: dict[int, Offset] = {}
    for cid in sorted(order, key=lambda c: (-depth[c], c)):  # 아래부터
        core[cid] = star_radius(counts[cid], depth[cid])
        extent[cid] = _place_kids(core[cid], children[cid], extent, offsets, gap_at(depth[cid] + 1))
    _place_kids(core[None], children[None], extent, offsets, gap_at(1))

    center: dict[int, Point] = {}
    for cid in order:  # 위에서부터(부모가 먼저)
        p = parent_of(cid) if cid not in children[None] else None
        base = center[p] if p is not None else (0.0, 0.0, 0.0)
        dx, dz = offsets[cid]
        center[cid] = (base[0] + dx, base[1], base[2] + dz)
    return HierarchyPlan(depth, children, core, extent, center)


def _place_kids(core: float, kids: Sequence[int], extent: dict[int, float], offsets: dict[int, Offset], gap: float) -> float:
    """kids 를 core 둘레에 놓고 offsets 에 적는다. 전체를 감싸는 반지름을 돌려준다."""
    out = core
    for cid, off in zip(kids, pack_offsets(core, [extent[k] for k in kids], gap)):
        offsets[cid] = off
        out = max(out, math.hypot(*off) + extent[cid])
    return out


def next_center(counts: Mapping[int, int], uncategorized_id: int | None, parents: Mapping[int, int | None],
                parent_id: int | None, parent_center: Point) -> Point:
    """parent_id 아래(None 이면 맨 위)에 새 카테고리(자료 0개)를 놓을 중심. 기존 중심은 다시 계산하지 않는다.

    지금 나무로 고리 계산을 하고 맨 끝(번호가 가장 크다) 자리를 쓴다. 다시 배치했을 때의 부모 기준 자리와 같다.
    """
    plan = plan_hierarchy(counts, uncategorized_id, parents)
    if parent_id is not None and parent_id in plan.depth:
        depth, core, kids = plan.depth[parent_id] + 1, plan.core[parent_id], plan.children[parent_id]
    else:
        depth, core, kids = 1, plan.core[None], plan.children[None]
        parent_center = (0.0, 0.0, 0.0) if parent_id is None else parent_center
    radii = [plan.extent[k] for k in kids] + [star_radius(0, depth)]
    dx, dz = pack_offsets(core, radii, gap_at(depth))[-1]
    return (parent_center[0] + dx, parent_center[1], parent_center[2] + dz)


CategoryRow = tuple[int, int | None, Point, int, int]  # (번호, 부모, 중심, 깊이, 바로 든 자료 수)


def cluster_extents(categories: Sequence[CategoryRow],
                    stars: Iterable[tuple[int | None, Point]]) -> dict[int, tuple[float, int]]:
    """번호 -> (묶음 반지름, 아래까지 합친 자료 수). 저장된 별 자리와 아래 카테고리 중심에서 잰다.

    묶음 반지름 = max(별 원 반지름, 자기 별까지의 가장 먼 거리, 아래 카테고리 중심까지의 거리 + 그 묶음 반지름).
    깊이가 깊은 것부터 계산하므로 부모가 순환해도 멈춘다.
    """
    rows = {c[0]: c for c in categories}
    own: dict[int, float] = {cid: star_radius(c[4], c[3]) for cid, c in rows.items()}
    for cid, pos in stars:
        c = rows.get(cid) if cid is not None else None
        if c is not None:
            own[cid] = max(own[cid], math.dist(pos, c[2]))
    extent: dict[int, float] = dict(own)
    total: dict[int, int] = {cid: max(c[4], 0) for cid, c in rows.items()}
    done: set[int] = set()
    for cid in sorted(rows, key=lambda k: (-rows[k][3], k)):
        done.add(cid)
        pid = rows[cid][1]
        if pid is None or pid not in rows or pid in done:
            continue
        extent[pid] = max(extent[pid], math.dist(rows[cid][2], rows[pid][2]) + extent[cid])
        total[pid] += total[cid]
    return {cid: (extent[cid], total[cid]) for cid in rows}
