"""FR31/FR32/FR35 자료 보기·고치기·삭제 등과 읽기 쪽 조회."""
import io
from datetime import timedelta

import pytest

from app.application.categories.read import CategoryQueries
from app.application.documents.purge import PurgeService
from app.application.documents.service import DocumentService
from app.application.documents.status import StatusQueries
from app.application.errors import AppError
from app.application.galaxy.read import GalaxyQueries
from app.application.ingest.intake import IntakeService
from app.domain.galaxy_layout import pending_position
from tests.unit.fakes import ACTOR, FakeBlobs, FakeUow, Store, now


@pytest.fixture
def env():
    store, blobs = Store(), FakeBlobs()
    uow = lambda: FakeUow(store)  # noqa: E731
    intake, svc = IntakeService(uow, blobs), DocumentService(uow, blobs)
    return store, blobs, intake, svc, uow


def make(intake, n=1, prefix="f"):
    ids = []
    for i in range(n):
        r = intake.upload_file(ACTOR, f"{prefix}{i}.md", None, io.BytesIO(f"# {prefix}{i}".encode()))
        ids.append(r["document"]["id"])
    return ids


def ready(store, doc_id, **kw):
    store.docs[doc_id].update(status="done", **kw)
    store.texts[doc_id] = {"markdown": "원래 본문", "converter": "text", "quality_note": None}


def test_detail_shape(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    ready(store, i)
    d = svc.get(i)
    assert d["body_markdown"] == "원래 본문" and d["row_version"] == 1 and d["has_original"] is True
    assert d["locks"] == {"title": False, "summary": False, "category": False} and d["converter"] == "text"
    assert d["created_at"].endswith("Z") and d["deleted_at"] is None


def test_missing_document(env):
    with pytest.raises(AppError) as e:
        env[3].get(999)
    assert e.value.code == "document.not_found"


def test_list_paginates_newest_first_with_total(env):
    _, _, intake, svc, _ = env
    ids = make(intake, 5)
    p1 = svc.list(limit=2)
    assert [x["id"] for x in p1["items"]] == ids[::-1][:2] and p1["total"] == 5 and p1["next_cursor"]
    p2 = svc.list(limit=2, cursor=p1["next_cursor"])
    assert [x["id"] for x in p2["items"]] == ids[::-1][2:4]
    p3 = svc.list(limit=2, cursor=p2["next_cursor"])
    assert len(p3["items"]) == 1 and p3["next_cursor"] is None


def test_list_filters_and_limit_bounds(env):
    store, _, intake, svc, _ = env
    a, b = make(intake, 2)
    store.docs[a]["status"] = "done"
    assert [x["id"] for x in svc.list(status="done")["items"]] == [a]
    assert svc.list(kind="memo")["total"] == 0
    assert len(svc.list(limit=0)["items"]) == 2  # 0 은 1 이상으로 올려진다가 아니라 기본값
    with pytest.raises(AppError):
        svc.list(cursor="!!!")


def test_patch_title_sets_lock_snapshot_audit_and_reindex(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    ready(store, i, summary="s")
    d = svc.patch(ACTOR, i, {"row_version": 1, "title": "새 제목"})
    assert d["title"] == "새 제목" and d["locks"]["title"] is True and d["locks"]["summary"] is False
    assert d["row_version"] == 2
    assert store.versions[0]["snapshot"]["title"] == "f0" and store.versions[0]["version_no"] == 1
    assert store.audit[-1]["action"] == "document.updated" and store.audit[-1]["detail"] == {"fields": ["title"]}
    rj = [j for j in store.jobs if j["kind"] == "reindex"]
    assert rj[0]["payload"]["scope"] == "meta" and rj[0]["lane"] == "ingest"


def test_patch_body_reindexes_all(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    ready(store, i)
    d = svc.patch(ACTOR, i, {"row_version": 1, "body_markdown": "고친 본문"})
    assert d["body_markdown"] == "고친 본문" and store.texts[i]["markdown"] == "고친 본문"
    assert [j["payload"]["scope"] for j in store.jobs if j["kind"] == "reindex"] == ["all"]
    assert d["locks"] == {"title": False, "summary": False, "category": False}


def test_patch_category_sets_user_and_lock_and_validates(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    d = svc.patch(ACTOR, i, {"row_version": 1, "category_id": 2})
    assert d["category"]["name"] == "브랜드" and d["category_by"] == "user" and d["locks"]["category"]
    assert not [j for j in store.jobs if j["kind"] == "reindex"]  # 카테고리는 조각에 안 들어간다
    with pytest.raises(AppError) as e:
        svc.patch(ACTOR, i, {"row_version": 2, "category_id": 77})
    assert e.value.code == "category.not_found"


def test_patch_explicit_unlock_wins(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    svc.patch(ACTOR, i, {"row_version": 1, "title": "x"})
    d = svc.patch(ACTOR, i, {"row_version": 2, "locks": {"title": False}})
    assert d["locks"]["title"] is False
    d = svc.patch(ACTOR, i, {"row_version": 3, "title": "y", "locks": {"title": False}})
    assert d["locks"]["title"] is False and d["title"] == "y"


def test_patch_conflict_returns_current_and_changes_nothing(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    svc.patch(ACTOR, i, {"row_version": 1, "title": "먼저"})
    with pytest.raises(AppError) as e:
        svc.patch(ACTOR, i, {"row_version": 1, "title": "나중"})
    assert e.value.code == "document.conflict" and e.value.detail["current"]["title"] == "먼저"
    assert store.docs[i]["title"] == "먼저" and len(store.versions) == 1


def test_patch_requires_row_version_and_existing_doc(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    with pytest.raises(AppError) as e:
        svc.patch(ACTOR, i, {"title": "x"})
    assert e.value.code == "document.invalid"
    with pytest.raises(AppError):
        svc.patch(ACTOR, 12345, {"row_version": 1})


def test_patch_with_no_change_does_nothing(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    d = svc.patch(ACTOR, i, {"row_version": 1, "title": "f0"})
    assert d["row_version"] == 1 and not store.versions


def test_failure_during_patch_leaves_no_partial_write(env):
    store, _, intake, svc, uow = env
    (i,) = make(intake)

    class Boom:
        def enqueue(self, *a, **k):
            raise RuntimeError

    def factory():
        u = FakeUow(store)
        u.jobs = Boom()
        return u

    with pytest.raises(RuntimeError):
        DocumentService(factory, FakeBlobs()).patch(ACTOR, i, {"row_version": 1, "title": "x"})
    assert store.docs[i]["title"] == "f0" and not store.versions and store.docs[i]["row_version"] == 1


def test_delete_sets_trash_and_hides(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    svc.delete(ACTOR, i)
    d = store.docs[i]
    assert d["deleted_at"] and d["purge_after"] - d["deleted_at"] >= timedelta(days=29)
    assert store.audit[-1]["action"] == "document.deleted"
    assert svc.list()["total"] == 0
    with pytest.raises(AppError):
        svc.delete(ACTOR, i)


def test_retry_enqueues_convert_or_fetch(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    store.docs[i].update(status="convert_failed", status_detail="convert.timeout")
    jid = svc.retry(ACTOR, i)
    assert store.docs[i]["status"] == "queued" and store.docs[i]["status_detail"] is None
    assert [j for j in store.jobs if j["id"] == jid][0]["kind"] == "convert"
    u = intake.add_url(ACTOR, "https://a.example.com/x")["id"]
    store.docs[u]["status"] = "convert_failed"
    job_id = svc.retry(ACTOR, u)
    assert [j for j in store.jobs if j["id"] == job_id][0]["kind"] == "fetch"


def test_retry_while_processing_is_busy(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    store.docs[i]["status"] = "converting"
    with pytest.raises(AppError) as e:
        svc.retry(ACTOR, i)
    assert e.value.code == "document.busy"


def test_reanalyze_enqueues_ai_job_and_sets_analyzing(env):
    store, _, intake, svc, _ = env
    (i,) = make(intake)
    ready(store, i)
    jid = svc.reanalyze(ACTOR, i)
    j = [x for x in store.jobs if x["id"] == jid][0]
    assert (j["kind"], j["lane"], j["document_id"]) == ("analyze", "ai", i) and store.docs[i]["status"] == "analyzing"
    assert j["payload"]["convert_failed"] is False


def test_original_for_file_only(env):
    store, blobs, intake, svc, _ = env
    (i,) = make(intake)
    path, name = svc.original(i)
    assert name == "f0.md" and path.startswith("/blob/")
    m = intake.add_memo(ACTOR, "t", "x")["id"]
    with pytest.raises(AppError):
        svc.original(m)


def test_purge_removes_old_trash_keeps_audit_and_original(env):
    store, blobs, intake, svc, uow = env
    old, fresh, live = make(intake, 3)
    for i in (old, fresh):
        svc.delete(ACTOR, i)
    store.docs[old]["purge_after"] = now() - timedelta(seconds=1)
    sha = store.docs[old]["content_hash"]
    assert PurgeService(uow, blobs).purge_due() == 1
    assert old not in store.docs and fresh in store.docs and live in store.docs
    assert sha not in blobs.files
    last = store.audit[-1]
    assert last["action"] == "document.purged" and last["target_title"] == "f0" and last["actor_kind"] == "system"


def test_purge_with_nothing_due(env):
    assert PurgeService(env[4], env[1]).purge_due() == 0


def test_categories_list_counts_and_hides_trash(env):
    store, _, intake, svc, uow = env
    a, b = make(intake, 2)
    svc.patch(ACTOR, a, {"row_version": 1, "category_id": 2})
    svc.delete(ACTOR, b)
    items = {c["name"]: c for c in CategoryQueries(uow).list()["items"]}
    assert items["브랜드"]["document_count"] == 1 and items["미분류"]["document_count"] == 0
    assert items["미분류"]["is_uncategorized"] is True and items["미분류"]["color_index"] == 0


def test_galaxy_places_unplaced_in_pending_ring(env):
    store, _, intake, svc, uow = env
    a, b = make(intake, 2)
    store.stars[a] = (1.0, 2.0, 3.0, 4)
    g = GalaxyQueries(uow).get()
    stars = {s["document_id"]: s for s in g["stars"]}
    assert stars[a]["position"] == [1.0, 2.0, 3.0] and stars[a]["pending"] is False
    assert stars[b]["pending"] is True and stars[b]["position"] == list(pending_position(b))
    assert g["layout_version"] == 4
    assert {c["name"] for c in g["categories"]} == {"미분류", "브랜드"}


def test_galaxy_reports_cluster_radius_and_totals_with_descendants(env):
    store, _, intake, svc, uow = env
    a, b, c = make(intake, 3)
    for d in (a, b, c):
        svc.patch(ACTOR, d, {"row_version": 1, "category_id": 2})
    store.stars[a] = (1.0, 0.0, 0.0, 1)
    g = GalaxyQueries(uow).get()
    cats = {x["name"]: x for x in g["categories"]}
    brand = cats["브랜드"]
    assert brand["document_count"] == 3 and brand["total_document_count"] == 3
    assert brand["radius"] > 0
    assert cats["미분류"]["total_document_count"] == 0


def test_galaxy_places_documents_that_finished_without_ai_inside_their_category(env):
    # 가져오기에서 AI 정리를 건너뛴 자료(analyze=false)는 별 자리를 받은 적이 없다. "처리 중" 고리가 아니라
    # 자기 카테고리 묶음 안에 보여야 한다(실제 자료 1,229건 중 910건이 고리에 있던 문제, BUGFIX_LOG 2026-12-01).
    store, _, intake, svc, uow = env
    a, b = make(intake, 2)
    svc.patch(ACTOR, a, {"row_version": 1, "category_id": 2})
    store.docs[a]["status"] = "done"   # 정리 없이 끝남, 별 자리 없음
    g = GalaxyQueries(uow).get()
    stars = {s["document_id"]: s for s in g["stars"]}
    brand = next(c for c in g["categories"] if c["name"] == "브랜드")
    assert stars[a]["pending"] is False
    dist = sum((p - q) ** 2 for p, q in zip(stars[a]["position"], brand["center"])) ** 0.5
    assert dist <= brand["radius"] + 1e-6
    assert stars[a]["position"] == GalaxyQueries(uow).get()["stars"][[s["document_id"] for s in g["stars"]].index(a)]["position"]
    assert stars[b]["pending"] is True   # 아직 처리 중인 자료는 그대로 고리에


def test_galaxy_excludes_trash_and_defaults_layout_version(env):
    store, _, intake, svc, uow = env
    (a,) = make(intake)
    svc.delete(ACTOR, a)
    g = GalaxyQueries(uow).get()
    assert g["stars"] == [] and g["layout_version"] == 1


def test_status_variants(env):
    store, _, intake, svc, uow = env
    a, b, c = make(intake, 3)
    store.docs[b]["status"] = "convert_failed"
    store.docs[c]["status"] = "done"
    q = StatusQueries(uow)
    s = q.get()
    assert s["ai"] == {"available": False, "reason": "ai.no_token"}
    assert s["documents"] == {"total": 3, "processing": 1, "failed": 1} and s["queue"] == {"ingest": 3, "ai": 0}
    store.settings["ai.token_present"] = True
    assert q.get()["ai"] == {"available": True, "reason": None}
    store.settings["ai_paused_until"] = (now() + timedelta(hours=1)).isoformat()
    assert q.get()["ai"] == {"available": False, "reason": "ai.quota"}
    store.settings["ai_paused_until"] = (now() - timedelta(hours=1)).isoformat()
    assert q.get()["ai"]["available"] is True
