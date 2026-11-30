"""FR71 버전 되돌리기와 FR33 관련 자료 (가짜 저장소)."""
import io

import pytest

from app.application.documents.related import RelatedService
from app.application.documents.service import DocumentService
from app.application.documents.versions import VersionService
from app.application.errors import AppError
from app.application.ingest.intake import IntakeService
from tests.unit.fakes import ACTOR, FakeBlobs, Store
from tests.unit.fakes_lane import LaneUow


@pytest.fixture
def env():
    store, blobs = Store(), FakeBlobs()
    uow = lambda: LaneUow(store)  # noqa: E731
    intake, docs = IntakeService(uow, blobs), DocumentService(uow, blobs)
    r = intake.upload_file(ACTOR, "a.md", None, io.BytesIO(b"# a"))
    doc_id = r["document"]["id"]
    store.docs[doc_id].update(status="done", title="원래 제목", summary="원래 요약", keywords=["x"], category_id=2)
    store.texts[doc_id] = {"markdown": "원래 본문", "converter": "text", "quality_note": None}
    return store, docs, VersionService(uow), RelatedService(uow, lambda: "m"), doc_id, intake


def edit(docs, doc_id, **body):
    cur = docs.get(doc_id)
    return docs.patch(ACTOR, doc_id, {"row_version": cur["row_version"], **body})


def test_list_is_newest_first_with_changed_fields(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2")
    edit(docs, i, summary="요약2", body_markdown="본문2")
    items = versions.list(i)["items"]
    assert [v["version_no"] for v in items] == [2, 1]
    assert items[0]["fields"] == ["summary", "body_markdown"] and items[1]["fields"] == ["title"]
    assert items[0]["changed_by"] == {"kind": "user", "login_id": "owner"} and items[0]["at"].endswith("Z")


def test_get_version_shows_snapshot_with_category(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2")
    out = versions.get(i, 1)
    assert out["snapshot"]["title"] == "원래 제목" and out["snapshot"]["category"]["name"] == "브랜드"
    assert out["version"]["fields"] == ["title"]


def test_unknown_document_or_version(env):
    _, _, versions, _, i, _ = env
    for call in (lambda: versions.list(999), lambda: versions.get(i, 5), lambda: versions.restore(ACTOR, i, 5)):
        with pytest.raises(AppError) as e:
            call()
    assert e.value.code == "version.not_found"
    with pytest.raises(AppError) as e:
        versions.list(999)
    assert e.value.code == "document.not_found"


def test_restore_writes_back_through_edit_path(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2", body_markdown="본문2", summary="요약2")
    before_jobs = len(store.jobs)
    out = versions.restore(ACTOR, i, 1)
    assert out["title"] == "원래 제목" and out["summary"] == "원래 요약" and out["body_markdown"] == "원래 본문"
    assert out["row_version"] == 3 and out["restore_notes"] == []
    assert len(store.versions) == 2  # 되돌리기 전 상태가 새 버전으로 남는다
    assert store.versions[-1]["snapshot"]["title"] == "제목2"
    assert store.audit[-1]["action"] == "document.version_restored" and store.audit[-1]["detail"]["version_no"] == 1
    reindex = store.jobs[before_jobs:]
    assert [(j["kind"], j["payload"]["scope"]) for j in reindex] == [("reindex", "all")]


def test_restore_can_be_undone(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2")
    versions.restore(ACTOR, i, 1)
    assert docs.get(i)["title"] == "원래 제목"
    versions.restore(ACTOR, i, 2)  # 되돌리기 전 상태(제목2)로 다시
    assert docs.get(i)["title"] == "제목2"


def test_restore_keeps_locks_as_in_snapshot(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2")  # 스냅샷 1: 잠금 없음. 이후 제목 잠금이 켜진다
    assert docs.get(i)["locks"]["title"] is True
    out = versions.restore(ACTOR, i, 1)
    assert out["locks"] == {"title": False, "summary": False, "category": False}


def test_restore_legacy_snapshot_without_locks_leaves_locks(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2")
    del store.versions[0]["snapshot"]["locks"]
    assert versions.restore(ACTOR, i, 1)["locks"]["title"] is True


def test_restore_with_missing_category_falls_back_with_note(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, category_id=1, title="제목2")
    store.categories[2]["deleted_at"] = "gone"
    out = versions.restore(ACTOR, i, 1)
    assert out["category"]["id"] == 1 and out["restore_notes"] == ["version.category_missing"]
    assert store.audit[-1]["detail"]["notes"] == ["version.category_missing"]


def test_restore_without_body_in_snapshot_keeps_body(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2", body_markdown="본문2")
    del store.versions[0]["snapshot"]["body_markdown"]
    out = versions.restore(ACTOR, i, 1)
    assert out["body_markdown"] == "본문2" and out["title"] == "원래 제목"
    assert store.jobs[-1]["payload"]["scope"] == "meta"


def test_restore_identical_state_is_a_noop(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2")
    versions.restore(ACTOR, i, 1)
    n = len(store.versions)
    out = versions.restore(ACTOR, i, 1)  # 이미 그 내용이다
    assert len(store.versions) == n and out["restore_notes"] == []


def test_restore_trashed_document_is_not_found(env):
    store, docs, versions, _, i, _ = env
    edit(docs, i, title="제목2")
    docs.delete(ACTOR, i)
    with pytest.raises(AppError) as e:
        versions.restore(ACTOR, i, 1)
    assert e.value.code == "document.not_found"


# --- 관련 자료 ---
def add_doc(intake, store, name, vec, deleted=False):
    r = intake.upload_file(ACTOR, name, None, io.BytesIO(name.encode()))
    i = r["document"]["id"]
    if vec is not None:
        store.doc_embeddings[i] = vec
    if deleted:
        store.docs[i]["deleted_at"] = "x"
    return i


def test_related_is_symmetric_above_threshold(env):
    store, _, _, related, a, intake = env
    store.doc_embeddings[a] = [1.0, 0.0]
    b = add_doc(intake, store, "b.md", [0.9, 0.1])
    c = add_doc(intake, store, "c.md", [0.0, 1.0])
    ra = [x["document"]["id"] for x in related.related(a)["items"]]
    rb = [x["document"]["id"] for x in related.related(b)["items"]]
    assert ra == [b] and a in rb and c not in ra and related.related(c)["items"] == []


def test_related_excludes_trashed_and_orders_by_score_with_limit(env):
    store, _, _, related, a, intake = env
    store.doc_embeddings[a] = [1.0, 0.0]
    near = add_doc(intake, store, "n.md", [1.0, 0.05])
    mid = add_doc(intake, store, "m.md", [1.0, 0.5])
    add_doc(intake, store, "t.md", [1.0, 0.0], deleted=True)
    out = related.related(a)["items"]
    assert [x["document"]["id"] for x in out] == [near, mid] and out[0]["score"] >= out[1]["score"]
    assert [x["document"]["id"] for x in related.related(a, limit=1)["items"]] == [near]


def test_related_empty_without_embedding_and_404_for_missing(env):
    store, _, _, related, a, _ = env
    assert related.related(a)["items"] == []
    with pytest.raises(AppError) as e:
        related.related(999)
    assert e.value.code == "document.not_found"
