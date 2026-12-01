"""FR114: `analyze=false` 로 올린 자료는 변환·색인 뒤 AI 정리 없이 done 으로 끝난다."""
from app.application.documents.service import DocumentService
from app.application.ports.jobs import Job
from app.domain.document_status import DocumentStatus as S, can_transition
from tests.unit.application.test_pipeline import build, job_of, upload
from tests.unit.fakes import ACTOR, FakeBlobs, FakeConverter, FakeUow


def skip(store, doc_id):
    for j in store.jobs:
        if j["kind"] == "convert" and j["document_id"] == doc_id:
            j["payload"] = {**j["payload"], "analyze": False}


def test_indexing_may_finish_as_done_but_not_other_shortcuts():
    assert can_transition(S.INDEXING, S.DONE)
    assert not can_transition(S.QUEUED, S.DONE) and not can_transition(S.CONVERTING, S.DONE)


def test_analyze_false_ends_done_without_an_analyze_job():
    store, intake, pipe = build()
    doc_id = upload(intake)
    skip(store, doc_id)
    pipe.handle_convert(job_of(store, "convert"))
    d = store.docs[doc_id]
    assert (d["status"], d["status_detail"]) == ("done", None)
    assert not [j for j in store.jobs if j["kind"] == "analyze"]
    assert store.chunks[doc_id] and store.texts[doc_id]["markdown"]  # 변환과 색인은 했다
    assert d["summary"] is None and d["keywords"] == []  # 정리는 비어 있다


def test_analyze_false_is_not_mixed_up_with_waiting_for_a_token():
    store, intake, pipe = build(ai=False)
    doc_id = upload(intake)
    skip(store, doc_id)
    pipe.handle_convert(job_of(store, "convert"))
    assert (store.docs[doc_id]["status"], store.docs[doc_id]["status_detail"]) == ("done", None)
    assert not [j for j in store.jobs if j["kind"] == "analyze"]
    # 같은 조건에서 analyze 를 줄이지 않은 자료는 지금처럼 waiting_ai
    other = upload(intake, "b.pdf", b"%PDF-1.4 other")
    pipe.handle_convert(next(Job(j["id"], j["kind"], j["lane"], j["payload"], j["document_id"], 1)
                             for j in store.jobs if j["kind"] == "convert" and j["document_id"] == other))
    assert store.docs[other]["status"] == "waiting_ai"
    assert [j["document_id"] for j in store.jobs if j["kind"] == "analyze"] == [other]


def test_analyze_false_with_a_conversion_failure_is_convert_failed_not_done():
    store, intake, pipe = build(converter=FakeConverter(error="convert.corrupt"))
    doc_id = upload(intake)
    skip(store, doc_id)
    pipe.handle_convert(job_of(store, "convert"))
    assert (store.docs[doc_id]["status"], store.docs[doc_id]["status_detail"]) == ("convert_failed", "convert.corrupt")
    assert not [j for j in store.jobs if j["kind"] == "analyze"]


def test_an_audit_entry_for_the_conversion_is_still_written():
    store, intake, pipe = build()
    doc_id = upload(intake)
    skip(store, doc_id)
    pipe.handle_convert(job_of(store, "convert"))
    assert store.audit[-1]["action"] == "document.converted"


def test_a_skipped_document_can_be_analyzed_later_with_reanalyze():
    store, intake, pipe = build()
    doc_id = upload(intake)
    skip(store, doc_id)
    pipe.handle_convert(job_of(store, "convert"))
    DocumentService(lambda: FakeUow(store), FakeBlobs()).reanalyze(ACTOR, doc_id)
    assert store.docs[doc_id]["status"] == "analyzing"
    job = [j for j in store.jobs if j["kind"] == "analyze"][-1]
    assert job["payload"]["reanalyze"] is True and job["document_id"] == doc_id
