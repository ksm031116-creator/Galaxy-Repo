"""FR71 버전 되돌리기의 순수 규칙."""
from app.domain.versions import changed_fields, plan_restore, snapshot_of

CURRENT = {
    "title": "새 제목", "summary": "새 요약", "keywords": ["b"], "category_id": 5, "markdown": "새 본문",
    "title_locked": True, "summary_locked": False, "category_locked": True,
}
OLD = {"title": "옛 제목", "summary": "옛 요약", "keywords": ["a"], "category_id": 3, "body_markdown": "옛 본문",
       "locks": {"title": False, "summary": True, "category": False}}


def test_snapshot_of_keeps_locks_and_body():
    s = snapshot_of(CURRENT)
    assert s["title"] == "새 제목" and s["body_markdown"] == "새 본문" and s["category_id"] == 5
    assert s["locks"] == {"title": True, "summary": False, "category": True}


def test_changed_fields_lists_only_differences():
    assert changed_fields(OLD, snapshot_of(CURRENT)) == ["title", "summary", "keywords", "category", "body_markdown"]
    assert changed_fields(snapshot_of(CURRENT), snapshot_of(CURRENT)) == []


def test_changed_fields_ignores_missing_keys():
    assert changed_fields({"title": "a"}, {"title": "a", "summary": "x"}) == []


def test_restore_writes_old_values_and_snapshot_locks():
    p = plan_restore(OLD, CURRENT, category_exists=True, uncategorized_id=1)
    assert p.fields == {"title": "옛 제목", "summary": "옛 요약", "keywords": ["a"], "category_id": 3,
                        "title_locked": False, "summary_locked": True, "category_locked": False}
    assert p.body == "옛 본문" and p.notes == [] and p.reindex_scope == "all"
    assert set(p.changed) == {"title", "summary", "keywords", "category", "body_markdown"}


def test_restore_falls_back_to_uncategorized_with_note():
    p = plan_restore(OLD, CURRENT, category_exists=False, uncategorized_id=1)
    assert p.fields["category_id"] == 1 and p.notes == ["version.category_missing"]


def test_restore_without_body_keeps_body_and_uses_meta_scope():
    old = {k: v for k, v in OLD.items() if k != "body_markdown"}
    p = plan_restore(old, CURRENT, category_exists=True, uncategorized_id=1)
    assert p.body is None and p.reindex_scope == "meta"


def test_legacy_snapshot_without_locks_leaves_locks_alone():
    old = {k: v for k, v in OLD.items() if k != "locks"}
    p = plan_restore(old, CURRENT, category_exists=True, uncategorized_id=1)
    assert not any(k.endswith("_locked") for k in p.fields)


def test_nothing_to_restore_when_identical():
    p = plan_restore(snapshot_of(CURRENT), CURRENT, category_exists=True, uncategorized_id=1)
    assert p.changed == [] and p.reindex_scope is None


def test_category_only_change_needs_no_reindex():
    old = {**snapshot_of(CURRENT), "category_id": 9}
    p = plan_restore(old, CURRENT, category_exists=True, uncategorized_id=1)
    assert p.changed == ["category"] and p.reindex_scope is None


def test_snapshot_without_markdown_has_no_body_key():
    s = snapshot_of({"title": "t", "category_id": 1})
    assert "body_markdown" not in s and s["locks"] == {"title": False, "summary": False, "category": False}
