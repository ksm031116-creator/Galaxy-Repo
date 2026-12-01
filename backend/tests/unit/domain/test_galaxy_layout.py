import math
import random

import pytest

from app.domain.galaxy_layout import (
    DEFAULT_RADIUS,
    PENDING_RING_RADIUS,
    PENDING_RING_SPREAD,
    category_center,
    pending_position,
    project_embedding,
    star_position,
)


def _emb(seed: int, dim: int = 384):
    r = random.Random(seed)
    return [r.uniform(-1, 1) for _ in range(dim)]


def test_category_center_deterministic_and_slot_zero_origin():
    assert category_center(3) == category_center(3)
    assert category_center(0) == (0.0, 0.0, 0.0)


def test_category_centers_spiral_outward_and_distinct():
    radii = [math.hypot(category_center(i)[0], category_center(i)[2]) for i in range(1, 30)]
    assert all(b > a for a, b in zip(radii, radii[1:]))
    assert len({category_center(i) for i in range(50)}) == 50


def test_category_center_uses_golden_angle():
    x1, _, z1 = category_center(1)
    x2, _, z2 = category_center(2)
    diff = (math.atan2(z2, x2) - math.atan2(z1, x1)) % (2 * math.pi)
    assert math.degrees(diff) == pytest.approx(137.5, abs=1e-6)


def test_category_center_rejects_negative_slot():
    with pytest.raises(ValueError):
        category_center(-1)


def test_adding_categories_does_not_move_existing_ones():
    before = [category_center(i) for i in range(5)]
    _ = [category_center(i) for i in range(5, 20)]
    assert before == [category_center(i) for i in range(5)]


def test_projection_is_fixed_and_bounded():
    e = _emb(1)
    a = project_embedding(e)
    assert a == project_embedding(list(e))
    assert len(a) == 3
    assert all(-1.0 < v < 1.0 for v in a)


def test_projection_independent_of_scale():
    e = _emb(2)
    assert project_embedding(e) == pytest.approx(project_embedding([v * 5 for v in e]))


def test_projection_similar_embeddings_are_closer_than_dissimilar():
    e = _emb(3)
    near = [v + 0.001 for v in e]
    far = _emb(99)
    assert math.dist(project_embedding(e), project_embedding(near)) < math.dist(
        project_embedding(e), project_embedding(far)
    )


def test_projection_rejects_empty_or_zero():
    with pytest.raises(ValueError):
        project_embedding([])
    with pytest.raises(ValueError):
        project_embedding([0.0] * 10)


def test_star_position_with_embedding_stays_near_center_and_flat():
    c = category_center(4)
    p = star_position(c, "doc-1", _emb(5), radius=40.0)
    assert math.dist(p, c) <= 40.0 * 1.8
    assert abs(p[1] - c[1]) <= 40.0 * 0.3 + 1e-9


def test_star_position_without_embedding_is_hash_seeded():
    c = category_center(2)
    a = star_position(c, "doc-7", None)
    assert a == star_position(c, "doc-7", None)
    assert a != star_position(c, "doc-8", None)
    assert star_position(c, 7, None) == star_position(c, "7", None)


def test_star_position_never_depends_on_other_documents():
    c = category_center(1)
    docs = {f"d{i}": _emb(i) for i in range(10)}
    first = {k: star_position(c, k, v) for k, v in docs.items()}
    docs.update({f"new{i}": _emb(100 + i) for i in range(10)})
    again = {k: star_position(c, k, v) for k, v in docs.items() if k in first}
    assert first == again


def test_empty_or_zero_embedding_falls_back_to_hash():
    c = category_center(1)
    assert star_position(c, "x", []) == star_position(c, "x", None)
    assert star_position(c, "x", [0.0] * 5) == star_position(c, "x", None)


def test_pending_position_deterministic_and_outside_categories():
    p = pending_position("doc-1")
    assert p == pending_position("doc-1")
    assert p != pending_position("doc-2")
    far = max(math.hypot(category_center(i)[0], category_center(i)[2]) for i in range(40))
    assert math.hypot(p[0], p[2]) > far


def test_pending_position_int_and_str_same():
    assert pending_position(5) == pending_position("5")


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_embedding_falls_back_to_hash(bad):
    c = category_center(1)
    pos = star_position(c, "x", [0.1, bad, 0.3])
    assert all(math.isfinite(v) for v in pos)
    assert pos == star_position(c, "x", None)


def test_tiny_embedding_falls_back_to_hash():
    c = category_center(1)
    assert star_position(c, "x", [1e-200] * 5) == star_position(c, "x", None)


def test_huge_embedding_overflowing_norm_falls_back_to_hash():
    c = category_center(1)
    assert star_position(c, "x", [1e200] * 5) == star_position(c, "x", None)


def test_pending_ring_clears_up_to_200_categories():
    inner = PENDING_RING_RADIUS - PENDING_RING_SPREAD
    for slot in range(200):
        x, _, z = category_center(slot)
        assert math.hypot(x, z) + DEFAULT_RADIUS < inner, slot
    for i in range(50):
        x, _, z = pending_position(f"doc-{i}")
        assert math.hypot(x, z) >= inner


def test_pending_ring_can_be_pushed_outside_a_bigger_galaxy():
    p = pending_position("doc-1", ring_radius=3000.0)
    assert math.hypot(p[0], p[2]) >= 3000.0 - PENDING_RING_SPREAD
    assert pending_position("doc-1") == pending_position("doc-1", ring_radius=PENDING_RING_RADIUS)
