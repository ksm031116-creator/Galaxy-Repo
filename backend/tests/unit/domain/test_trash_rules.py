"""FR70 휴지통 규칙: 보관 만료 시각, 복구할 카테고리 정하기."""
from datetime import datetime, timedelta, timezone

from app.domain import trash as t

UNCAT = 1


def live(parent=None):
    return {"parent_id": parent, "deleted": False, "merged_into_id": None}


def removed(parent=None):
    return {"parent_id": parent, "deleted": True, "merged_into_id": None}


def merged(into, parent=None):
    return {"parent_id": parent, "deleted": True, "merged_into_id": into}


def test_purge_at_is_deleted_time_plus_30_days():
    d = datetime(2026, 11, 1, 3, 4, 5, tzinfo=timezone.utc)
    assert t.TRASH_DAYS == 30 and t.purge_at(d) == d + timedelta(days=30)


def test_surviving_category_is_kept():
    r = t.resolve_restore_category(3, {1: live(), 2: live(), 3: live(2)}, UNCAT)
    assert (r.category_id, r.reason) == (3, None) and not r.changed


def test_merged_category_goes_to_the_one_it_was_merged_into():
    r = t.resolve_restore_category(3, {1: live(), 2: live(), 3: merged(2)}, UNCAT)
    assert (r.category_id, r.reason, r.changed) == (2, "merged", True)


def test_merge_chain_is_followed():
    r = t.resolve_restore_category(4, {1: live(), 2: live(), 3: merged(2), 4: merged(3)}, UNCAT)
    assert (r.category_id, r.reason) == (2, "merged")


def test_removed_category_falls_back_to_nearest_surviving_ancestor():
    c = {1: live(), 2: live(), 3: removed(2), 4: removed(3)}
    r = t.resolve_restore_category(4, c, UNCAT)
    assert (r.category_id, r.reason) == (2, "ancestor")


def test_removed_with_no_surviving_ancestor_falls_back_to_uncategorized():
    c = {1: live(), 3: removed(None)}
    r = t.resolve_restore_category(3, c, UNCAT)
    assert (r.category_id, r.reason) == (UNCAT, "uncategorized")


def test_all_ancestors_removed_goes_to_uncategorized():
    c = {1: live(), 2: removed(None), 3: removed(2)}
    assert t.resolve_restore_category(3, c, UNCAT).category_id == UNCAT


def test_unknown_or_missing_category_goes_to_uncategorized():
    assert t.resolve_restore_category(99, {1: live()}, UNCAT).reason == "uncategorized"
    assert t.resolve_restore_category(None, {1: live()}, UNCAT).category_id == UNCAT


def test_merge_into_removed_category_continues_up_the_tree():
    c = {1: live(), 2: live(), 3: removed(2), 4: merged(3)}
    r = t.resolve_restore_category(4, c, UNCAT)
    assert (r.category_id, r.changed) == (2, True)


def test_cycles_do_not_hang():
    c = {1: live(), 2: merged(3), 3: merged(2)}
    assert t.resolve_restore_category(2, c, UNCAT).category_id == UNCAT
