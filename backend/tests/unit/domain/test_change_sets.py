"""FR72 AI 작업 묶음 되돌리기의 순수 규칙."""
from app.domain.change_sets import plan_revert


def item(field, before, after, target_type="document", target_id=1):
    return {"target_type": target_type, "target_id": target_id, "field": field, "before": before, "after": after}


def doc(**kw):
    base = dict(title="AI 제목", summary="AI 요약", keywords=["ai"], category_id=7, category_reason="AI 이유",
                title_locked=False, summary_locked=False, category_locked=False)
    return {**base, **kw}


def run(items, docs=None, cats=None, existing=frozenset({1, 2, 7})):
    return plan_revert(items, docs if docs is not None else {1: doc()}, cats or {},
                       category_exists=lambda c: c in existing, uncategorized_id=2)


ALL = [item("title", "옛 제목", "AI 제목"), item("summary", None, "AI 요약"), item("keywords", [], ["ai"]),
       item("category_id", 1, 7), item("category_reason", None, "AI 이유")]


def test_restores_every_before_value():
    p = run(ALL)
    assert p.doc_changes == {1: {"title": "옛 제목", "summary": None, "keywords": [], "category_id": 1,
                                 "category_reason": None}}
    assert p.skipped == [] and p.notes == []


def test_skips_fields_changed_by_a_person_since():
    p = run(ALL, {1: doc(title="사람 제목", keywords=["x"])})
    assert set(p.doc_changes[1]) == {"summary", "category_id", "category_reason"}
    assert {(s["field"], s["reason"]) for s in p.skipped} == {("title", "changed"), ("keywords", "changed")}


def test_skips_locked_fields():
    p = run(ALL, {1: doc(title_locked=True, category_locked=True)})
    assert set(p.doc_changes[1]) == {"summary", "keywords"}
    assert {s["reason"] for s in p.skipped} == {"locked"} and len(p.skipped) == 3


def test_category_reason_follows_category_when_category_skipped():
    p = run(ALL, {1: doc(category_id=9)})
    assert "category_id" not in p.doc_changes[1] and "category_reason" not in p.doc_changes[1]


def test_missing_before_category_falls_back_to_uncategorized():
    p = run([item("category_id", 5, 7)], existing={2, 7})
    assert p.doc_changes[1]["category_id"] == 2 and p.notes == ["change_set.category_missing"]
    assert run([item("category_id", None, 7)]).doc_changes[1]["category_id"] == 2


def test_trashed_or_missing_document_is_skipped():
    p = run(ALL, {})
    assert p.doc_changes == {} and {s["reason"] for s in p.skipped} == {"unavailable"}


def test_category_rename_and_unmerge():
    items = [item("name", "옛 이름", "새 이름", "category", 5), item("merged_into_id", None, 3, "category", 6)]
    p = run(items, {}, {5: {"name": "새 이름", "merged_into_id": None}, 6: {"name": "x", "merged_into_id": 3}})
    assert p.category_ops == [("rename", 5, "옛 이름"), ("unmerge", 6, None)]


def test_category_changed_since_is_skipped_and_created_is_kept():
    items = [item("name", "옛", "새", "category", 5), item("merged_into_id", None, 3, "category", 6),
             item("created", None, {"name": "n"}, "category", 8), item("name", "a", "b", "category", 9)]
    p = run(items, {}, {5: {"name": "사람이 바꿈", "merged_into_id": None}, 6: {"name": "x", "merged_into_id": 4}})
    assert p.category_ops == []
    assert [s["reason"] for s in p.skipped] == ["changed", "changed", "kept", "unavailable"]


def test_unknown_field_is_skipped():
    p = run([item("weird", 1, 2)])
    assert p.doc_changes == {} and p.skipped[0]["reason"] == "unsupported"
