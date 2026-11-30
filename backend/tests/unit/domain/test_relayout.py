"""다시 배치 계산 (설계 §9.1-9)."""
import math

from app.domain.galaxy_layout import DEFAULT_RADIUS, star_position
from app.domain.relayout import StarInput, category_radius, plan_categories, plan_stars


def test_categories_get_compact_slots_in_id_order_and_uncategorized_sits_at_origin():
    placed = plan_categories({1: 3, 7: 2, 4: 5}, uncategorized_id=1)
    assert placed[1].slot_index is None and placed[1].center == (0.0, 0.0, 0.0)
    assert (placed[4].slot_index, placed[7].slot_index) == (1, 2)


def test_same_input_gives_same_result():
    a = plan_categories({2: 10, 3: 40}, None)
    assert a == plan_categories({3: 40, 2: 10}, None)


def test_big_categories_get_a_bigger_radius_and_wider_spacing():
    assert category_radius(0) == category_radius(25) == DEFAULT_RADIUS
    assert category_radius(100) == DEFAULT_RADIUS * 2
    small = plan_categories({2: 1, 3: 1}, None)
    big = plan_categories({2: 100, 3: 1}, None)
    d_small = math.dist(small[2].center, small[3].center)
    d_big = math.dist(big[2].center, big[3].center)
    assert d_big > d_small


def test_stars_follow_their_category_and_orphans_go_to_uncategorized():
    placed = plan_categories({1: 1, 5: 2}, uncategorized_id=1)
    stars = plan_stars([StarInput(10, 5, [1.0, 0.0]), StarInput(11, 99, None), StarInput(12, None, None)],
                       placed, uncategorized_id=1)
    assert stars[10] == star_position(placed[5].center, 10, [1.0, 0.0], placed[5].radius)
    assert stars[11] == star_position((0.0, 0.0, 0.0), 11, None, placed[1].radius)
    assert set(stars) == {10, 11, 12}


def test_empty_galaxy_is_fine():
    assert plan_categories({}, None) == {} and plan_stars([], {}, None) == {}


def test_children_are_placed_near_their_parent_with_unique_slots():
    from app.domain.category_path import child_center
    counts = {1: 0, 2: 5, 3: 5, 4: 5, 5: 5}
    parents = {3: 2, 4: 3, 5: 2}  # 2 > 3 > 4, 2 > 5
    placed = plan_categories(counts, 1, parents)
    assert placed[3].center == child_center(placed[2].center, placed[3].slot_index, 2)
    assert placed[4].center == child_center(placed[3].center, placed[4].slot_index, 3)
    assert placed[5].center == child_center(placed[2].center, placed[5].slot_index, 2)
    assert len({p.slot_index for p in placed.values()}) == len(placed)
    assert plan_categories(counts, 1, parents) == placed  # 결정적


def test_flat_input_and_dead_parents_behave_like_before():
    counts = {1: 0, 2: 1, 3: 1}
    assert plan_categories(counts, 1, {2: None, 3: 99}) == plan_categories(counts, 1)
