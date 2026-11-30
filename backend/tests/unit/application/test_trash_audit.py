"""FR60~FR63 변경 로그 읽기, FR70 휴지통 목록·복구·완전 삭제, include_descendants."""
import io
from datetime import timedelta

import pytest

from app.application.audit.read import AuditQueries
from app.application.audit.writer import Actor
from app.application.documents.service import DocumentService
from app.application.errors import AppError
from app.application.ingest.intake import IntakeService
from app.application.trash.service import TrashService
from tests.unit.accounts_fakes import T0, AccountsUow, AccStore
from tests.unit.fakes import FakeBlobs

OWNER = Actor(kind="user", account_id=1, login_id="owner", role="owner")
MEMBER = Actor(kind="user", account_id=5, login_id="kim", role="member")


@pytest.fixture
def env():
    store, blobs = AccStore("approved"), FakeBlobs()
    uow = lambda: AccountsUow(store)  # noqa: E731
    return dict(store=store, blobs=blobs, intake=IntakeService(uow, blobs), docs=DocumentService(uow, blobs),
                trash=TrashService(uow, blobs), audit=AuditQueries(uow))


def add(env, name="a.md", actor=OWNER, category=None):
    r = env["intake"].upload_file(actor, name, None, io.BytesIO(name.encode()))
    doc_id = r["document"]["id"]
    if category:
        env["store"].docs[doc_id]["category_id"] = category
    return doc_id


def actions(env):
    return [a["action"] for a in env["store"].audit]


# ---- 휴지통 목록 ----
def test_trash_lists_deleted_documents_with_purge_at_30_days_after_deletion(env):
    d1, d2 = add(env, "a.md"), add(env, "b.md")
    env["docs"].delete(OWNER, d1)
    env["docs"].delete(MEMBER, d2)
    items = env["trash"].list(MEMBER)["items"]
    assert [i["id"] for i in items] == [d2, d1] or [i["id"] for i in items] == [d1, d2]
    deleted = env["store"].docs[d1]["deleted_at"]
    one = next(i for i in items if i["id"] == d1)
    assert one["purge_at"] == (deleted + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert one["deleted_at"] and one["title"] == "a" and one["category"]["name"] == "미분류"


def test_trash_is_empty_when_nothing_deleted_and_hides_live_documents(env):
    add(env)
    assert env["trash"].list(OWNER) == {"items": []}


def test_document_in_trash_is_404_from_get(env):
    d = add(env)
    env["docs"].delete(OWNER, d)
    with pytest.raises(AppError) as e:
        env["docs"].get(d)
    assert e.value.code == "document.not_found"


# ---- 복구 ----
def test_restore_brings_back_summary_category_and_versions_and_requeues_reindex(env):
    d = add(env, category=2)
    env["store"].docs[d].update(summary="요약", title="제목", status="done")
    env["store"].versions.append(dict(document_id=d, version_no=1, snapshot={}, kind="user"))
    env["docs"].delete(OWNER, d)
    out = env["trash"].restore(MEMBER, d)
    assert out["summary"] == "요약" and out["category"]["id"] == 2 and out["deleted_at"] is None
    assert out["restore_detail"] == {"category_changed": False, "reason": None, "original_category_id": None}
    assert len(env["store"].versions) == 1 and env["docs"].get(d)["title"] == "제목"
    job = env["store"].jobs[-1]
    assert (job["kind"], job["lane"], job["payload"]) == ("reindex", "ingest", {"document_id": d, "scope": "all"})
    e = env["store"].audit[-1]
    assert e["action"] == "document.restored" and e["actor_login_id"] == "kim" and e["target_title"] == "제목"


def test_restore_when_category_was_removed_falls_back_to_uncategorized_and_says_so(env):
    d = add(env, category=2)
    env["docs"].delete(OWNER, d)
    env["store"].categories[2]["deleted_at"] = T0
    out = env["trash"].restore(OWNER, d)
    assert out["category"]["id"] == 1
    assert out["restore_detail"] == {"category_changed": True, "reason": "uncategorized", "original_category_id": 2}
    assert env["store"].audit[-1]["detail"]["reason"] == "uncategorized"


def test_restore_when_category_was_removed_uses_nearest_surviving_ancestor(env):
    s = env["store"]
    s.categories[3] = {**s.categories[2], "id": 3, "parent_id": 2}
    s.categories[4] = {**s.categories[2], "id": 4, "parent_id": 3}
    d = add(env, category=4)
    env["docs"].delete(OWNER, d)
    s.categories[4]["deleted_at"] = T0
    s.categories[3]["deleted_at"] = T0
    out = env["trash"].restore(OWNER, d)
    assert out["category"]["id"] == 2 and out["restore_detail"]["reason"] == "ancestor"


def test_restore_when_category_was_merged_goes_to_the_merge_target(env):
    s = env["store"]
    s.categories[3] = {**s.categories[2], "id": 3, "merged_into_id": None}
    d = add(env, category=2)
    env["docs"].delete(OWNER, d)
    s.categories[2].update(deleted_at=T0, merged_into_id=3)
    out = env["trash"].restore(OWNER, d)
    assert out["category"]["id"] == 3 and out["restore_detail"]["reason"] == "merged"


def test_restore_of_a_live_or_missing_document_is_404(env):
    d = add(env)
    for target in (d, 999):
        with pytest.raises(AppError) as e:
            env["trash"].restore(OWNER, target)
        assert e.value.code == "document.not_found"


def test_restored_document_is_listed_again(env):
    d = add(env)
    env["docs"].delete(OWNER, d)
    assert env["docs"].list()["total"] == 0
    env["trash"].restore(OWNER, d)
    assert [i["id"] for i in env["docs"].list()["items"]] == [d] and env["trash"].list(OWNER)["items"] == []


# ---- 완전 삭제 ----
def test_purge_removes_row_and_original_but_keeps_audit_rows_with_the_title(env):
    d = add(env, "keep.md")
    h = env["store"].docs[d]["content_hash"]
    env["docs"].delete(OWNER, d)
    env["trash"].purge(OWNER, d)
    assert d not in env["store"].docs and h not in env["blobs"].files
    entries = [a for a in env["store"].audit if a["target_id"] == d]
    assert [a["action"] for a in entries] == ["document.created", "document.deleted", "document.purged"]
    assert all(a["target_title"] == "keep" for a in entries)
    assert env["store"].audit[-1]["detail"] == {"original_name": "keep.md"}


def test_member_cannot_purge_and_nothing_changes(env):
    d = add(env)
    env["docs"].delete(OWNER, d)
    with pytest.raises(AppError) as e:
        env["trash"].purge(MEMBER, d)
    assert e.value.code == "auth.forbidden" and d in env["store"].docs and "document.purged" not in actions(env)


def test_purge_of_a_live_document_is_refused(env):
    d = add(env)
    with pytest.raises(AppError) as e:
        env["trash"].purge(OWNER, d)
    assert e.value.code == "document.not_found" and d in env["store"].docs


def test_actor_without_a_role_cannot_do_anything(env):
    nobody = Actor(kind="user", account_id=9, login_id="x")
    for call in (lambda: env["trash"].list(nobody), lambda: env["trash"].restore(nobody, 1),
                 lambda: env["audit"].list(nobody)):
        with pytest.raises(AppError) as e:
            call()
        assert e.value.code == "auth.forbidden"


# ---- 변경 로그 읽기 ----
def seed_audit(env):
    s = env["store"]
    a, b = add(env, "a.md", OWNER), add(env, "b.md", MEMBER)
    env["docs"].delete(MEMBER, b)
    s.audit.append(dict(id=len(s.audit) + 1, at=T0, actor_kind="ai", actor_account_id=1, actor_login_id="owner",
                        on_behalf_of="kim", action="document.analyzed", target_type="document", target_id=a,
                        target_title="a", detail={"x": 1}, change_set_id=None))
    s.audit.append(dict(id=len(s.audit) + 1, at=T0, actor_kind="system", actor_account_id=None, actor_login_id=None,
                        on_behalf_of=None, action="document.purged", target_type=None, target_id=None,
                        target_title=None, detail=None, change_set_id=None))
    return a, b


def test_audit_is_newest_first_and_has_the_contract_shape(env):
    a, _ = seed_audit(env)
    items = env["audit"].list(MEMBER)["items"]
    ids = [i["id"] for i in items]
    assert ids == sorted(ids, reverse=True) and items[0]["actor"] == {"kind": "system", "login_id": None}
    assert items[0]["target"] is None and items[0]["detail"] == {}
    ai = items[1]
    assert ai["actor"] == {"kind": "ai", "login_id": "owner", "on_behalf_of": "kim"}
    assert ai["target"] == {"type": "document", "id": a, "title": "a"} and ai["at"] == "2026-11-30T12:00:00Z"


def test_audit_filters(env):
    a, b = seed_audit(env)
    q = env["audit"]
    assert {i["actor"]["kind"] for i in q.list(OWNER, actor_kind="ai")["items"]} == {"ai"}
    assert {i["action"] for i in q.list(OWNER, action="document.created")["items"]} == {"document.created"}
    assert {i["target"]["id"] for i in q.list(OWNER, document_id=b)["items"]} == {b}
    kim = q.list(OWNER, login_id="kim")["items"]  # 직접 한 일과 대신 한 일 모두
    assert {i["action"] for i in kim} == {"document.created", "document.deleted", "document.analyzed"}
    assert q.list(OWNER, login_id="nobody")["items"] == []
    with pytest.raises(AppError) as e:
        q.list(OWNER, actor_kind="robot")
    assert e.value.code == "audit.invalid"


def test_audit_cursor_paging_covers_everything_without_overlap(env):
    seed_audit(env)
    q, seen, cursor = env["audit"], [], None
    while True:
        page = q.list(OWNER, limit=2, cursor=cursor)
        seen += [i["id"] for i in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == sorted(set(seen), reverse=True) and len(seen) == len(env["store"].audit)
    with pytest.raises(AppError) as e:
        q.list(OWNER, cursor="@@@")
    assert e.value.code == "cursor.invalid"
    assert len(q.list(OWNER, limit=-1)["items"]) == 1  # 아래쪽 경계


def test_audit_service_has_no_way_to_change_entries(env):
    assert not any(hasattr(AuditQueries, n) for n in ("update", "delete", "remove", "clear", "append"))


# ---- 하위 카테고리 포함 목록 ----
def test_list_with_include_descendants(env):
    s = env["store"]
    s.categories[3] = {**s.categories[2], "id": 3, "parent_id": 2}
    s.categories[4] = {**s.categories[2], "id": 4, "parent_id": None}
    d2, d3, d4 = add(env, "a.md", category=2), add(env, "b.md", category=3), add(env, "c.md", category=4)
    only = env["docs"].list(category_id=2)
    both = env["docs"].list(category_id=2, include_descendants=True)
    assert [i["id"] for i in only["items"]] == [d2] and only["total"] == 1
    assert sorted(i["id"] for i in both["items"]) == [d2, d3] and both["total"] == 2
    assert d4 not in [i["id"] for i in both["items"]]
    assert env["docs"].list(include_descendants=True)["total"] == 3  # category_id 없이는 그냥 전체


def test_include_descendants_hides_trashed_documents(env):
    s = env["store"]
    s.categories[3] = {**s.categories[2], "id": 3, "parent_id": 2}
    d = add(env, category=3)
    env["docs"].delete(OWNER, d)
    assert env["docs"].list(category_id=2, include_descendants=True)["items"] == []
