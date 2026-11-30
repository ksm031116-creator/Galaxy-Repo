from app.domain.related import MIN_SCORE, clamp_limit, cosine, select_related


def test_cosine_is_symmetric_and_bounded():
    a, b = [1.0, 2.0, 3.0], [3.0, 1.0, 0.5]
    assert cosine(a, b) == cosine(b, a)
    assert abs(cosine(a, a) - 1.0) < 1e-9 and abs(cosine([1, 0], [0, 1])) < 1e-9


def test_cosine_degenerate_inputs():
    assert cosine([], [1.0]) == 0.0 and cosine([0.0, 0.0], [1.0, 1.0]) == 0.0 and cosine([1.0], [1.0, 2.0]) == 0.0


def test_select_filters_below_threshold_sorts_and_limits():
    out = select_related({1: 0.9, 2: MIN_SCORE - 0.01, 3: 0.7, 4: 0.7, 5: MIN_SCORE}, limit=3)
    assert out == [(1, 0.9), (3, 0.7), (4, 0.7)]
    assert select_related({1: 0.9}, limit=5, min_score=0.95) == []
    assert select_related({}, 5) == []


def test_pair_above_threshold_appears_on_both_sides():
    vecs = {1: [1.0, 0.1], 2: [1.0, 0.2], 3: [0.0, 1.0]}
    def related(i):
        return {j for j, _ in select_related({j: cosine(vecs[i], v) for j, v in vecs.items() if j != i}, 5)}
    assert 2 in related(1) and 1 in related(2) and not related(3)


def test_clamp_limit():
    assert clamp_limit(None) == 5 and clamp_limit(0) == 5 and clamp_limit(-3) == 1 and clamp_limit(999) == 50
