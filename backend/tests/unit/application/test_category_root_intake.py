"""FR116·FR117: 올릴 때 category_root 와 title, 나중에 PATCH 로 뿌리 바꾸기 (메모리 가짜 저장소)."""
import io
from dataclasses import replace

import pytest

from app.application.documents.service import DocumentService
from app.application.errors import AppError
from app.application.ingest.intake import IntakeService
from tests.unit.fakes import ACTOR, FakeBlobs, FakeUow, Store, now

OWNER = replace(ACTOR, role="owner")
MEMBER = replace(ACTOR, account_id=2, login_id="member", role="member")


@pytest.fixture
def env():
    store, blobs = Store(), FakeBlobs()
    uow = lambda: FakeUow(store)  # noqa: E731
    return store, IntakeService(uow, blobs), DocumentService(uow, blobs)


def put(svc, name="x.py", data=b"x = 1\n", actor=OWNER, **form):
    return svc.upload_file(actor, name, "text/x-python", io.BytesIO(data), **form)


def names(store):
    return [(c["name"], c["parent_id"], c["depth"]) for c in store.categories.values() if c["id"] > 2]


# --- 올리기: category_root ---

def test_upload_creates_the_missing_path_and_puts_the_document_in_the_root_unlocked(env):
    store, svc, _ = env
    r = put(svc, category_root="학습 > 텍스트 처리", analyze="false")
    doc = store.docs[r["document"]["id"]]
    leaf = next(c for c in store.categories.values() if c["name"] == "텍스트 처리")
    top = next(c for c in store.categories.values() if c["name"] == "학습")
    assert (top["parent_id"], top["depth"], leaf["parent_id"], leaf["depth"]) == (None, 1, top["id"], 2)
    assert doc["category_root_id"] == leaf["id"] and doc["category_id"] == leaf["id"]
    assert doc["category_locked"] is False and doc["category_by"] is None  # 사람이 정한 것으로 치지 않는다
    assert r["document"]["category"]["name"] == "텍스트 처리"
    created = [a for a in store.audit if a["action"] == "category.created"]
    assert [a["target_title"] for a in created] == ["학습", "텍스트 처리"]
    assert store.audit[-1]["detail"]["category_root"] == "학습 > 텍스트 처리"


def test_existing_path_is_reused_even_when_spaces_and_case_differ(env):
    store, svc, _ = env
    put(svc, "a.py", b"a\n", category_root="브랜드 > 사례")
    before = names(store)
    r = put(svc, "b.py", b"b\n", category_root="  브 랜드>사례 ")
    assert names(store) == before
    leaf = next(c for c in store.categories.values() if c["name"] == "사례")
    assert store.docs[r["document"]["id"]]["category_root_id"] == leaf["id"]


def test_first_level_root_can_be_an_existing_category(env):
    store, svc, _ = env
    r = put(svc, category_root="브랜드")
    assert names(store) == [] and store.docs[r["document"]["id"]]["category_root_id"] == 2


def test_a_deleted_category_is_not_reused_a_new_one_is_made(env):
    store, svc, _ = env
    store.categories[2]["deleted_at"] = now()
    r = put(svc, category_root="브랜드")
    new = store.docs[r["document"]["id"]]["category_root_id"]
    assert new not in (1, 2) and store.categories[new]["name"] == "브랜드"


def test_the_new_nodes_follow_the_ai_rules_for_colour_slot_and_centre(env):
    store, svc, _ = env
    put(svc, category_root="새 분야 > 아래")
    top, child = [c for c in store.categories.values() if c["id"] > 2]
    assert top["slot_index"] and child["slot_index"] == top["slot_index"] + 1
    assert child["color_index"] == top["color_index"] and top["center_x"] is not None and child["center_x"] is not None
    assert top["description"] is None


@pytest.mark.parametrize("bad", ["a > b > c > d > e", "학습 > > x", "가" * 31, "미분류", "  >  "])
def test_bad_root_is_refused_before_anything_is_stored(env, bad):
    store, svc, _ = env
    with pytest.raises(AppError) as e:
        put(svc, category_root=bad)
    assert e.value.code == "request.invalid" and e.value.detail == {"field": "category_root"}
    assert store.docs == {} and names(store) == [] and store.jobs == [] and store.audit == []


def test_root_depth_follows_the_configured_maximum(env):
    store, svc, _ = env
    store.settings["category_max_depth"] = 2
    with pytest.raises(AppError):
        put(svc, category_root="a > b > c")
    assert put(svc, category_root="a > b")["result"] == "created"


def test_member_cannot_give_a_root_or_a_title(env):
    store, svc, _ = env
    for form in ({"category_root": "학습"}, {"title": "제목"}):
        with pytest.raises(AppError) as e:
            put(svc, actor=MEMBER, **form)
        assert e.value.code == "auth.forbidden"
    assert store.docs == {} and names(store) == []
    assert put(svc, actor=MEMBER)["result"] == "created"


def test_blank_values_count_as_not_given_even_for_a_member(env):
    store, svc, _ = env
    r = put(svc, actor=MEMBER, category_root="  ", title="")
    doc = store.docs[r["document"]["id"]]
    assert doc["category_root_id"] is None and doc["category_id"] == 1 and doc["title"] == "x"


def test_duplicate_upload_changes_nothing_not_even_categories(env):
    store, svc, _ = env
    put(svc)
    snapshot = (dict(store.docs[2]), names(store), len(store.audit), len(store.jobs))
    again = put(svc, category_root="학습 > 텍스트 처리", title="다른 제목")
    assert again["result"] == "duplicate"
    assert (store.docs[2], names(store), len(store.audit), len(store.jobs)) == snapshot


def test_the_convert_job_is_the_plain_one_so_the_ai_can_still_run(env):
    store, svc, _ = env
    r = put(svc, category_root="학습")
    assert store.jobs[-1]["payload"] == {"document_id": r["document"]["id"]}


# --- 올리기: title ---

def test_title_replaces_the_file_name_from_the_start_without_a_lock_or_version(env):
    store, svc, _ = env
    r = put(svc, "__init__.py", title="  ga/pkg/__init__.py \n")
    doc = store.docs[r["document"]["id"]]
    assert doc["title"] == "ga/pkg/__init__.py" and r["document"]["title"] == "ga/pkg/__init__.py"
    assert doc["title_locked"] is False and store.versions == []  # 처음부터 그 제목이다. 고친 기록이 없다


def test_without_title_the_file_name_is_used_as_before(env):
    store, svc, _ = env
    assert put(svc, "common.json", b"{}")["document"]["title"] == "common"


@pytest.mark.parametrize("bad", ["가" * 121, "\x00\x01", "\x00\n"])
def test_bad_title_is_refused(env, bad):
    store, svc, _ = env
    with pytest.raises(AppError) as e:
        put(svc, title=bad)
    assert e.value.code == "request.invalid" and e.value.detail == {"field": "title"}
    assert store.docs == {}


def test_title_with_several_files_is_refused_and_nothing_is_stored(env):
    store, svc, _ = env
    files = [("a.py", None, io.BytesIO(b"a\n")), ("b.py", None, io.BytesIO(b"b\n"))]
    with pytest.raises(AppError) as e:
        svc.upload_files(OWNER, files, title="제목")
    assert e.value.code == "request.invalid" and e.value.detail == {"field": "title"}
    assert store.docs == {}
    ok = svc.upload_files(OWNER, files, category_root="학습")  # 뿌리는 여러 파일에 같이 적용한다
    assert [i["result"] for i in ok] == ["created", "created"]
    assert len({d["category_root_id"] for d in store.docs.values()}) == 1 and None not in {d["category_root_id"] for d in store.docs.values()}


def test_title_with_one_file_in_a_list_works(env):
    store, svc, _ = env
    (r,) = svc.upload_files(OWNER, [("a.py", None, io.BytesIO(b"a\n"))], title="내 제목")
    assert r["document"]["title"] == "내 제목"


# --- PATCH ---

def patch(docs, actor, doc_id, store, **body):
    return docs.patch(actor, doc_id, {"row_version": store.docs[doc_id]["row_version"], **body})


def test_patch_sets_the_root_and_moves_a_document_that_is_outside(env):
    store, svc, docs = env
    i = put(svc)["document"]["id"]
    out = patch(docs, OWNER, i, store, category_root="학습 > 텍스트 처리")
    leaf = next(c for c in store.categories.values() if c["name"] == "텍스트 처리")
    assert store.docs[i]["category_root_id"] == leaf["id"] and store.docs[i]["category_id"] == leaf["id"]
    assert store.docs[i]["category_locked"] is False and store.docs[i]["category_by"] is None
    assert out["category_root"] == {"id": leaf["id"], "name": "텍스트 처리",
                                    "path": [{"id": leaf["parent_id"], "name": "학습"},
                                             {"id": leaf["id"], "name": "텍스트 처리"}]}
    assert len(store.versions) == 1 and store.audit[-1]["action"] == "document.updated"  # 카테고리 변경이라 이전 상태가 남는다
    assert store.audit[-1]["detail"]["fields"] == ["category_id", "category_root"]


def test_patch_root_alone_makes_no_version_when_the_document_is_already_inside(env):
    store, svc, docs = env
    i = put(svc, category_root="학습 > 텍스트 처리")["document"]["id"]
    leaf = store.docs[i]["category_id"]
    top = store.categories[leaf]["parent_id"]
    out = patch(docs, OWNER, i, store, category_root="학습")
    assert store.docs[i]["category_root_id"] == top and store.docs[i]["category_id"] == leaf  # 뿌리 아래라 그대로
    assert store.versions == [] and out["category_root"]["name"] == "학습"
    assert store.audit[-1]["detail"]["fields"] == ["category_root"]


def test_patch_null_removes_only_the_root(env):
    store, svc, docs = env
    i = put(svc, category_root="학습")["document"]["id"]
    cid = store.docs[i]["category_id"]
    out = patch(docs, OWNER, i, store, category_root=None)
    assert store.docs[i]["category_root_id"] is None and store.docs[i]["category_id"] == cid
    assert out["category_root"] is None and store.versions == []


def test_patch_null_on_a_document_without_root_is_a_no_op(env):
    store, svc, docs = env
    i = put(svc)["document"]["id"]
    version = store.docs[i]["row_version"]
    patch(docs, OWNER, i, store, category_root=None)
    assert store.docs[i]["row_version"] == version and store.audit[-1]["action"] == "document.created"


def test_patch_root_respects_a_category_the_owner_locked(env):
    store, svc, docs = env
    i = put(svc)["document"]["id"]
    store.docs[i].update(category_id=2, category_locked=True)
    patch(docs, OWNER, i, store, category_root="학습")
    assert store.docs[i]["category_id"] == 2 and store.docs[i]["category_root_id"] is not None


def test_patch_root_is_owner_only_and_checked_before_anything_else(env):
    store, svc, docs = env
    i = put(svc)["document"]["id"]
    with pytest.raises(AppError) as e:
        patch(docs, MEMBER, i, store, category_root="학습")
    assert e.value.code == "auth.forbidden"
    with pytest.raises(AppError) as e:
        patch(docs, MEMBER, i, store, category_root=None)
    assert e.value.code == "auth.forbidden" and names(store) == []
    patch(docs, MEMBER, i, store, summary="요약")  # 뿌리가 없으면 팀원의 고치기는 지금처럼 된다


@pytest.mark.parametrize("bad", ["", "a > > b", "a > b > c > d > e", 5, "미분류"])
def test_patch_bad_root_is_400_and_creates_nothing(env, bad):
    store, svc, docs = env
    i = put(svc)["document"]["id"]
    with pytest.raises(AppError) as e:
        patch(docs, OWNER, i, store, category_root=bad)
    assert e.value.code == "request.invalid" and e.value.detail == {"field": "category_root"}
    assert names(store) == [] and store.docs[i]["category_root_id"] is None


def test_detail_shows_the_root_and_hides_it_when_the_category_is_deleted(env):
    store, svc, docs = env
    i = put(svc, category_root="학습")["document"]["id"]
    assert docs.get(i)["category_root"]["name"] == "학습"
    assert "category_root" not in docs.list()["items"][0]
    store.categories[store.docs[i]["category_root_id"]]["deleted_at"] = now()
    assert docs.get(i)["category_root"] is None


def test_detail_root_is_null_when_not_set(env):
    store, svc, docs = env
    i = put(svc)["document"]["id"]
    assert docs.get(i)["category_root"] is None
