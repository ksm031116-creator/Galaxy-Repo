"""FR71 버전 되돌리기의 순수 규칙."""
from app.domain.versions import changed_fields, plan_restore, snapshot_at, snapshot_of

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


# --- 그 버전 시점의 전체 모습 (본문·원본 채움 규칙) ---

H1 = {"content_hash": "h1", "original_name": "a.py", "mime": "text/x-python", "size_bytes": 9}
H2 = {"content_hash": "h2", "original_name": "a2.py", "mime": "text/x-python", "size_bytes": 12}


def _v(no, **snap):
    return {"version_no": no, "snapshot": {"title": f"t{no}", **snap}}


def test_snapshot_at_keeps_body_and_original_it_already_has():
    versions = [_v(1, body_markdown="B1", original=H1), _v(2, body_markdown="B2", original=H2)]
    got = snapshot_at(versions, 1)
    assert got["body_markdown"] == "B1" and got["original"] == H1


def test_snapshot_at_fills_missing_body_and_original_from_the_nearest_later_snapshot():
    versions = [_v(1), _v(2, body_markdown="B1", original=H1), _v(3), _v(4, body_markdown="B2", original=H2)]
    assert snapshot_at(versions, 1)["body_markdown"] == "B1" and snapshot_at(versions, 1)["original"] == H1
    assert snapshot_at(versions, 3)["body_markdown"] == "B2" and snapshot_at(versions, 3)["original"] == H2
    assert snapshot_at(versions, 1)["title"] == "t1"  # 다른 칸은 그대로


def test_snapshot_at_leaves_the_cells_out_when_no_later_snapshot_has_them():
    got = snapshot_at([_v(1), _v(2)], 1)
    assert "body_markdown" not in got and "original" not in got


def test_snapshot_at_works_on_unsorted_input_and_does_not_touch_the_rows():
    versions = [_v(2, body_markdown="B1"), _v(1)]
    assert snapshot_at(versions, 1)["body_markdown"] == "B1"
    assert "body_markdown" not in versions[1]["snapshot"]
    assert snapshot_at(versions, 9) is None


def test_restore_brings_back_original_and_lists_it_as_changed():
    old = {**OLD, "original": H1}
    cur = {**CURRENT, "content_hash": "h2", "original_name": "a2.py", "mime": "text/x-python", "size_bytes": 12}
    p = plan_restore(old, cur, category_exists=True, uncategorized_id=1)
    assert p.original == H1 and p.changed[-2:] == ["body_markdown", "original"]


def test_restore_with_same_body_but_different_original_is_not_skipped():
    cur = {**CURRENT, "content_hash": "h2", "original_name": "a2.py", "mime": "text/x-python", "size_bytes": 12}
    old = {**snapshot_of(CURRENT), "original": H1}
    p = plan_restore(old, cur, category_exists=True, uncategorized_id=1)
    assert p.changed == ["original"] and p.original == H1 and p.reindex_scope is None


def test_restore_with_same_original_does_not_touch_it():
    cur = {**CURRENT, "content_hash": "h1", "original_name": "a.py", "mime": "text/x-python", "size_bytes": 9}
    p = plan_restore({**OLD, "original": H1}, cur, category_exists=True, uncategorized_id=1)
    assert p.original is None and "original" not in p.changed


def test_restore_without_original_in_snapshot_leaves_original_alone():
    p = plan_restore(OLD, {**CURRENT, "content_hash": "h2"}, category_exists=True, uncategorized_id=1)
    assert p.original is None and "original" not in p.changed


def test_restore_brings_back_category_reason_even_when_it_was_empty():
    cur = {**CURRENT, "category_reason": "AI가 나중에 붙인 이유"}
    assert plan_restore({**OLD, "category_reason": None}, cur, category_exists=True,
                        uncategorized_id=1).fields["category_reason"] is None
    assert plan_restore({**OLD, "category_reason": "옛 이유"}, cur, category_exists=True,
                        uncategorized_id=1).fields["category_reason"] == "옛 이유"


def test_restore_leaves_category_reason_alone_for_snapshots_without_it():
    p = plan_restore(OLD, {**CURRENT, "category_reason": "그대로"}, category_exists=True, uncategorized_id=1)
    assert "category_reason" not in p.fields


def test_snapshot_of_keeps_category_reason():
    assert snapshot_of({**CURRENT, "category_reason": "이유"})["category_reason"] == "이유"
