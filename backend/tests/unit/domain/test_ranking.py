import pytest

from app.domain.ranking import ChunkRef, fuse_and_group, group_by_document, rrf_fuse


def test_rrf_scores_and_order():
    fused = dict(rrf_fuse([["a", "b"], ["b", "c"]], k=60))
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["c"] == pytest.approx(1 / 62)
    order = [i for i, _ in rrf_fuse([["a", "b"], ["b", "c"]])]
    assert order == ["b", "a", "c"]


def test_rrf_empty_inputs():
    assert rrf_fuse([]) == []
    assert rrf_fuse([[], []]) == []


def test_rrf_single_list_keeps_order():
    assert [i for i, _ in rrf_fuse([["x", "y", "z"]])] == ["x", "y", "z"]


def test_rrf_duplicate_in_one_list_counts_once():
    fused = dict(rrf_fuse([["a", "a", "b"]]))
    assert fused["a"] == pytest.approx(1 / 61)


def test_rrf_ties_are_stable_by_first_appearance():
    order = [i for i, _ in rrf_fuse([["a"], ["b"]])]
    assert order == ["a", "b"]


def _ref(cid, doc, ord_=1, text="t"):
    return ChunkRef(chunk_id=cid, document_id=doc, ord=ord_, text=text)


def test_group_picks_best_chunk_and_bonus_for_multiple_hits():
    scored = [
        (_ref(1, "d1", 1, "first"), 0.03),
        (_ref(2, "d1", 2, "second"), 0.02),
        (_ref(3, "d2", 1, "other"), 0.031),
    ]
    results = group_by_document(scored)
    by_doc = {r.document_id: r for r in results}
    assert by_doc["d1"].best_chunk_id == 1
    assert by_doc["d1"].best_text == "first"
    assert by_doc["d1"].hit_count == 2
    assert by_doc["d1"].score > 0.03
    assert by_doc["d2"].hit_count == 1
    assert by_doc["d2"].score == pytest.approx(0.031)
    assert [r.document_id for r in results] == ["d1", "d2"]


def test_group_marks_meta_chunk_best():
    r = group_by_document([(_ref(1, "d", 0, "meta"), 0.5), (_ref(2, "d", 3, "body"), 0.1)])[0]
    assert r.best_is_meta is True


def test_group_limit_and_empty():
    scored = [(_ref(i, f"d{i}"), 1.0 / (i + 1)) for i in range(30)]
    assert len(group_by_document(scored, limit=20)) == 20
    assert group_by_document([]) == []
    assert group_by_document(scored, limit=0) == []


def test_fuse_and_group_end_to_end():
    kw = [_ref(1, "d1", 1, "k1"), _ref(2, "d2", 1, "k2")]
    sem = [_ref(2, "d2", 1, "k2"), _ref(3, "d3", 1, "s3")]
    results = fuse_and_group(kw, sem)
    assert results[0].document_id == "d2"
    assert {r.document_id for r in results} == {"d1", "d2", "d3"}


def test_fuse_and_group_keyword_only_when_semantic_missing():
    kw = [_ref(1, "d1"), _ref(2, "d2")]
    assert [r.document_id for r in fuse_and_group(kw, [])] == ["d1", "d2"]
    assert fuse_and_group([], []) == []


def test_same_chunk_passed_twice_counts_once():
    a = _ref(1, "d1", 1, "first")
    b = _ref(2, "d1", 2, "second")
    twice = group_by_document([(a, 0.03), (b, 0.02), (a, 0.03)])
    once = group_by_document([(a, 0.03), (b, 0.02)])
    assert twice == once
    assert twice[0].hit_count == 2


def test_equal_but_distinct_ref_objects_with_same_id_count_once():
    r = group_by_document([(_ref(1, "d1", 1, "t"), 0.03), (_ref(1, "d1", 1, "t"), 0.03)])
    assert r[0].hit_count == 1
    assert r[0].score == pytest.approx(0.03)
