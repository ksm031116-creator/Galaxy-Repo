"""계층 배치 (FR118, 설계 §9.1-10): 아래 카테고리는 부모 묶음 안에, 형제 묶음은 겹치지 않는다."""
import math
import time

import pytest

from app.domain.galaxy_hierarchy import (
    cluster_extents,
    gap_at,
    next_center,
    plan_hierarchy,
    pack_offsets,
    star_radius,
)
from app.domain.relayout import plan_categories

EPS = 1e-6


def _flat(p):
    return (p[0], p[2])


def _assert_tree_is_nested_and_apart(placed, parents):
    """모든 카테고리: 자기 묶음이 부모 묶음 안에 있고, 형제 묶음끼리(그리고 부모의 별 원과) 겹치지 않는다."""
    children: dict = {}
    for cid, pid in parents.items():
        if cid in placed:
            children.setdefault(pid if pid in placed else None, []).append(cid)
    for cid, p in placed.items():
        pid = parents.get(cid)
        if pid in placed:
            parent = placed[pid]
            d = math.dist(_flat(p.center), _flat(parent.center))
            assert d + p.extent <= parent.extent + EPS, (cid, pid)
            assert d - p.extent >= parent.radius - EPS, (cid, "overlaps the parent's own stars")
    for sibs in children.values():
        for i, a in enumerate(sibs):
            for b in sibs[i + 1:]:
                d = math.dist(_flat(placed[a].center), _flat(placed[b].center))
                assert d >= placed[a].extent + placed[b].extent - EPS, (a, b)


def _tree(depth: int, fan: int, docs: int):
    """깊이 depth, 가지 fan 개짜리 나무. 번호 2부터(1은 미분류)."""
    counts, parents = {1: 0}, {1: None}
    level = [None]
    nid = 2
    for _ in range(depth):
        nxt = []
        for p in level:
            for _ in range(fan):
                counts[nid], parents[nid] = docs, p
                nxt.append(nid)
                nid += 1
        level = nxt
    return counts, parents


# ---- 별 반지름과 간격 ----

def test_star_radius_grows_with_documents_and_shrinks_with_depth():
    assert star_radius(300, 1) > star_radius(30, 1) > star_radius(3, 1)
    assert star_radius(0, 1) > star_radius(0, 2) > star_radius(0, 3) > star_radius(0, 4) > 0
    # 300개가 든 카테고리는 점 하나처럼 뭉치지 않는다(자료 하나당 넓이가 일정하다)
    assert star_radius(300, 2) ** 2 / 300 == pytest.approx(star_radius(100, 2) ** 2 / 100)
    assert star_radius(300, 2) > 60
    assert star_radius(-5, 1) == star_radius(0, 1)


def test_gap_shrinks_with_depth():
    assert gap_at(1) > gap_at(2) > gap_at(3) > gap_at(4) > 0


# ---- 앞줄 배치(D3 packSiblings) ----

def test_pack_offsets_never_overlap_and_stay_outside_the_core():
    radii = [30.0, 5.0, 12.0, 80.0, 7.0, 7.0, 40.0] * 4
    core, gap = 25.0, 6.0
    offs = pack_offsets(core, radii, gap)
    assert len(offs) == len(radii)
    for i, (x, z) in enumerate(offs):
        assert math.hypot(x, z) - radii[i] >= core + gap - EPS
        for j in range(i):
            d = math.hypot(x - offs[j][0], z - offs[j][1])
            assert d >= radii[i] + radii[j] + gap - EPS, (i, j)


def test_pack_offsets_adding_one_more_keeps_the_earlier_ones():
    radii = [10.0, 20.0, 5.0, 8.0]
    assert pack_offsets(3.0, radii + [6.0], 2.0)[:4] == pack_offsets(3.0, radii, 2.0)


def test_pack_offsets_empty():
    assert pack_offsets(10.0, [], 2.0) == []


# ---- 나무 전체 ----

def test_children_sit_inside_their_parent_and_siblings_do_not_overlap():
    counts, parents = _tree(depth=3, fan=3, docs=7)
    placed = plan_categories(counts, 1, parents)
    _assert_tree_is_nested_and_apart(placed, parents)


def test_depth_four_tree_is_nested():
    counts, parents = _tree(depth=4, fan=2, docs=3)
    placed = plan_categories(counts, 1, parents)
    assert len(placed) == len(counts)
    _assert_tree_is_nested_and_apart(placed, parents)


def test_top_level_clusters_stay_clear_of_uncategorized_at_the_origin():
    counts = {1: 40, 2: 5, 3: 5}
    placed = plan_categories(counts, 1, {})
    assert placed[1].center == (0.0, 0.0, 0.0)
    for cid in (2, 3):
        d = math.dist(_flat(placed[cid].center), (0.0, 0.0))
        assert d - placed[cid].extent >= placed[1].radius - EPS


def test_same_input_same_result_regardless_of_dict_order():
    counts, parents = _tree(depth=3, fan=3, docs=4)
    a = plan_categories(counts, 1, parents)
    b = plan_categories(dict(reversed(list(counts.items()))), 1, dict(reversed(list(parents.items()))))
    assert a == b


def test_siblings_are_ordered_by_id():
    counts = {1: 0, 2: 10, 3: 1, 4: 1, 5: 1}
    parents = {3: 2, 4: 2, 5: 2}
    plan = plan_hierarchy(counts, 1, parents)
    assert plan.children[2] == (3, 4, 5)
    assert plan.children[None] == (2,)


def test_big_tree_200_categories_and_300_documents_in_one_is_fast_and_nested():
    counts, parents = {1: 0}, {1: None}
    nid = 2
    tops = []
    for t in range(2):
        counts[nid], parents[nid] = 1, None
        tops.append(nid)
        nid += 1
    mids = []
    for t in tops:
        for _ in range(9):
            counts[nid], parents[nid] = 2, t
            mids.append(nid)
            nid += 1
    while nid < 202:
        counts[nid], parents[nid] = 8, mids[nid % len(mids)]
        nid += 1
    counts[50] = 300
    started = time.perf_counter()
    placed = plan_categories(counts, 1, parents)
    elapsed = time.perf_counter() - started
    assert len(placed) == 201
    assert elapsed < 1.0
    _assert_tree_is_nested_and_apart(placed, parents)
    assert placed[50].radius > 4 * placed[51].radius  # 300개짜리는 넓게 퍼진다


def test_cycles_and_dead_parents_fall_back_to_top_level():
    counts = {1: 0, 2: 1, 3: 1, 4: 1}
    parents = {2: 3, 3: 2, 4: 99}
    placed = plan_categories(counts, 1, parents)
    assert set(placed) == {1, 2, 3, 4}
    plan = plan_hierarchy(counts, 1, parents)
    assert 4 in plan.children[None]


# ---- 새 카테고리 하나 더하기 ----

def test_next_center_places_a_new_child_next_to_its_siblings_without_overlap():
    counts = {1: 0, 2: 20, 3: 6, 4: 9}
    parents = {3: 2, 4: 2}
    placed = plan_categories(counts, 1, parents)
    before = {cid: p.center for cid, p in placed.items()}
    c = next_center(counts, 1, parents, 2, placed[2].center)
    # 기존 중심은 그대로이고(다시 계산하지 않는다), 새 자리는 형제와 부모의 별 원에서 떨어져 있다
    assert {cid: p.center for cid, p in placed.items()} == before
    new_r = star_radius(0, 2)
    for sib in (3, 4):
        assert math.dist(_flat(c), _flat(placed[sib].center)) >= placed[sib].extent + new_r - EPS
    assert math.dist(_flat(c), _flat(placed[2].center)) - new_r >= placed[2].radius - EPS


def test_next_center_matches_what_relayout_would_give_relative_to_the_parent():
    counts = {1: 0, 2: 20, 3: 6, 4: 9}
    parents = {3: 2, 4: 2}
    placed = plan_categories(counts, 1, parents)
    c = next_center(counts, 1, parents, 2, placed[2].center)
    after = plan_categories({**counts, 5: 0}, 1, {**parents, 5: 2})
    rel_new = (c[0] - placed[2].center[0], c[2] - placed[2].center[2])
    rel_relayout = (after[5].center[0] - after[2].center[0], after[5].center[2] - after[2].center[2])
    assert rel_new == pytest.approx(rel_relayout)


def test_next_center_for_a_new_top_level_category_goes_around_the_origin():
    counts = {1: 10, 2: 5}
    placed = plan_categories(counts, 1, {})
    c = next_center(counts, 1, {}, None, (0.0, 0.0, 0.0))
    assert c[1] == 0.0
    assert math.dist(_flat(c), _flat(placed[2].center)) >= placed[2].extent + star_radius(0, 1) - EPS
    assert math.dist(_flat(c), (0.0, 0.0)) - star_radius(0, 1) >= placed[1].radius - EPS


def test_next_center_on_an_empty_galaxy():
    c = next_center({}, None, {}, None, (0.0, 0.0, 0.0))
    assert all(math.isfinite(v) for v in c)


# ---- 화면에 내줄 실제 묶음 크기 ----

def test_cluster_extents_wrap_children_and_stars_and_sum_counts():
    cats = [
        (1, None, (0.0, 0.0, 0.0), 1, 2),
        (2, 1, (50.0, 0.0, 0.0), 2, 3),
        (3, 2, (60.0, 0.0, 0.0), 3, 1),
        (4, None, (-200.0, 0.0, 0.0), 1, 0),
    ]
    stars = [(1, (5.0, 0.0, 0.0)), (2, (50.0, 0.0, 9.0)), (3, (60.0, 0.0, 4.0)), (99, (1e6, 0.0, 0.0))]
    out = cluster_extents(cats, stars)
    assert out[3] == (pytest.approx(max(4.0, star_radius(1, 3))), 1)
    r3 = out[3][0]
    assert out[2][0] >= 10.0 + r3 - EPS and out[2][0] >= 9.0
    assert out[1][0] >= 50.0 + out[2][0] - EPS
    assert (out[1][1], out[2][1], out[4][1]) == (6, 4, 0)
    assert out[4][0] == pytest.approx(star_radius(0, 1))


def test_cluster_extents_survive_a_parent_cycle():
    cats = [(1, 2, (0.0, 0.0, 0.0), 1, 1), (2, 1, (10.0, 0.0, 0.0), 2, 1)]
    out = cluster_extents(cats, [])
    assert set(out) == {1, 2}
