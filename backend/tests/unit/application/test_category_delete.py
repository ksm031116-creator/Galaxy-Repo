"""FR18 카테고리 지우기: 아래 카테고리까지 함께, 살아 있는 자료가 있으면 거절, 휴지통 자료만 있으면 허용."""
import io

import pytest

from app.application.audit.writer import Actor
from app.application.categories.delete import CategoryDeleteService
from app.application.documents.service import DocumentService
from app.application.errors import AppError
from app.application.ingest.intake import IntakeService
from app.application.trash.service import TrashService
from tests.unit.accounts_fakes import T0, AccountsUow, AccStore, _CategoryTree
from tests.unit.fakes import FakeBlobs

OWNER = Actor(kind="user", account_id=1, login_id="owner", role="owner")
MEMBER = Actor(kind="user", account_id=5, login_id="kim", role="member")
# 1 미분류 / 2 마케팅 > 3 브랜딩 사례 > 4 해외 / 5 자연과학
MKT, BRAND, CASES, SCI = 2, 3, 4, 5


class _TreeWithDelete(_CategoryTree):
    """어댑터가 하는 일을 메모리로: 살아 있는 카테고리의 정보, 살아 있는 자료 수, 지우기."""

    def live_info(self, category_id):
        c = self.s.categories.get(category_id)
        if c is None or c["deleted_at"]:
            return None
        path, cur = [], c
        while cur is not None:
            path.insert(0, cur["name"])
            cur = self.s.categories.get(cur["parent_id"]) if cur["parent_id"] else None
        return {"id": c["id"], "name": c["name"], "is_uncategorized": c["description"] == "uncategorized", "path": path}

    def live_document_count(self, ids):
        return sum(1 for d in self.s.docs.values() if d["category_id"] in ids and not d["deleted_at"])

    def soft_delete(self, ids):
        for i in ids:
            self.s.categories[i]["deleted_at"] = T0


class Uow(AccountsUow):
    def __init__(self, store):
        super().__init__(store)
        self.category_tree = _TreeWithDelete(store)


@pytest.fixture
def env():
    store, blobs = AccStore("approved"), FakeBlobs()
    base = store.categories[2]
    base.update(name="마케팅")
    store.categories[3] = {**base, "id": 3, "name": "브랜딩 사례", "parent_id": 2, "depth": 2}
    store.categories[4] = {**base, "id": 4, "name": "해외", "parent_id": 3, "depth": 3}
    store.categories[5] = {**base, "id": 5, "name": "자연과학", "parent_id": None}
    uow = lambda: Uow(store)  # noqa: E731
    return dict(store=store, intake=IntakeService(uow, blobs), docs=DocumentService(uow, blobs),
                trash=TrashService(uow, blobs), svc=CategoryDeleteService(uow))


def add(env, name, category):
    r = env["intake"].upload_file(OWNER, name, None, io.BytesIO(name.encode()))
    doc_id = r["document"]["id"]
    env["store"].docs[doc_id]["category_id"] = category
    return doc_id


def alive(env):
    return sorted(i for i, c in env["store"].categories.items() if not c["deleted_at"])


def test_an_empty_category_is_deleted(env):
    env["svc"].delete(OWNER, SCI)
    assert alive(env) == [1, 2, 3, 4]


def test_the_whole_subtree_goes_with_it_and_the_rest_stays(env):
    env["svc"].delete(OWNER, MKT)
    assert alive(env) == [1, 5]


def test_deleting_a_middle_category_keeps_the_parent(env):
    env["svc"].delete(OWNER, BRAND)
    assert alive(env) == [1, 2, 5]


def test_a_live_document_in_the_category_blocks_it_with_the_count(env):
    add(env, "a.md", MKT)
    add(env, "b.md", MKT)
    with pytest.raises(AppError) as e:
        env["svc"].delete(OWNER, MKT)
    assert e.value.code == "category.not_empty" and e.value.detail == {"document_count": 2}
    assert alive(env) == [1, 2, 3, 4, 5]
    assert not any(a["action"] == "category.deleted" for a in env["store"].audit)


def test_a_live_document_deep_below_also_blocks_the_top_category(env):
    add(env, "a.md", CASES)
    with pytest.raises(AppError) as e:
        env["svc"].delete(OWNER, MKT)
    assert e.value.code == "category.not_empty" and e.value.detail == {"document_count": 1}
    assert alive(env) == [1, 2, 3, 4, 5]


def test_documents_in_a_sibling_branch_do_not_block(env):
    add(env, "a.md", SCI)
    env["svc"].delete(OWNER, MKT)
    assert alive(env) == [1, 5]


def test_documents_that_are_only_in_the_trash_do_not_block(env):
    d = add(env, "a.md", CASES)
    env["docs"].delete(OWNER, d)
    env["svc"].delete(OWNER, MKT)
    assert alive(env) == [1, 5]
    assert env["store"].docs[d]["category_id"] == CASES  # 자료는 그대로 그 번호를 가리킨다


def test_restoring_a_trashed_document_after_the_whole_branch_was_deleted_goes_to_uncategorized(env):
    d = add(env, "a.md", CASES)
    env["docs"].delete(OWNER, d)
    env["svc"].delete(OWNER, MKT)
    out = env["trash"].restore(OWNER, d)
    assert out["category"]["id"] == 1
    assert out["restore_detail"] == {"category_changed": True, "reason": "uncategorized", "original_category_id": CASES}


def test_restoring_goes_to_the_nearest_surviving_parent_when_only_the_lower_part_was_deleted(env):
    d = add(env, "a.md", CASES)
    env["docs"].delete(OWNER, d)
    env["svc"].delete(OWNER, BRAND)  # 브랜딩 사례 + 해외
    out = env["trash"].restore(OWNER, d)
    assert out["category"]["id"] == MKT
    assert out["restore_detail"]["reason"] == "ancestor" and out["restore_detail"]["original_category_id"] == CASES


def test_the_uncategorized_category_is_protected_even_when_empty(env):
    with pytest.raises(AppError) as e:
        env["svc"].delete(OWNER, 1)
    assert e.value.code == "category.protected"
    assert 1 in alive(env)


def test_the_uncategorized_category_is_protected_even_when_it_holds_documents(env):
    add(env, "a.md", 1)
    with pytest.raises(AppError) as e:
        env["svc"].delete(OWNER, 1)
    assert e.value.code == "category.protected"


@pytest.mark.parametrize("target", [999, 0, -1])
def test_an_unknown_number_is_404(env, target):
    with pytest.raises(AppError) as e:
        env["svc"].delete(OWNER, target)
    assert e.value.code == "category.not_found"


def test_an_already_deleted_category_is_404(env):
    env["svc"].delete(OWNER, MKT)
    for gone in (MKT, BRAND, CASES):
        with pytest.raises(AppError) as e:
            env["svc"].delete(OWNER, gone)
        assert e.value.code == "category.not_found"


def test_a_member_is_refused_before_anything_else_is_looked_at(env):
    for target in (SCI, 999, 1):
        with pytest.raises(AppError) as e:
            env["svc"].delete(MEMBER, target)
        assert e.value.code == "auth.forbidden"
    assert alive(env) == [1, 2, 3, 4, 5]


def test_a_visitor_without_a_role_is_refused(env):
    with pytest.raises(AppError) as e:
        env["svc"].delete(Actor(kind="user", account_id=None, login_id=None), SCI)
    assert e.value.code == "auth.forbidden"


def test_the_deletion_is_written_to_the_audit_log_with_path_and_descendant_count(env):
    env["svc"].delete(OWNER, MKT)
    entry = env["store"].audit[-1]
    assert entry["action"] == "category.deleted"
    assert (entry["target_type"], entry["target_id"], entry["target_title"]) == ("category", MKT, "마케팅")
    assert entry["detail"] == {"path": ["마케팅"], "descendant_count": 2}
    assert (entry["actor_kind"], entry["actor_login_id"]) == ("user", "owner")


def test_the_audit_path_of_a_nested_category_runs_from_the_top(env):
    env["svc"].delete(OWNER, BRAND)
    entry = env["store"].audit[-1]
    assert entry["target_title"] == "브랜딩 사례"
    assert entry["detail"] == {"path": ["마케팅", "브랜딩 사례"], "descendant_count": 1}


def test_a_leaf_has_zero_descendants_in_the_audit_detail(env):
    env["svc"].delete(OWNER, CASES)
    assert env["store"].audit[-1]["detail"]["descendant_count"] == 0
