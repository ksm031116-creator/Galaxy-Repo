"""FR03/FR06/FR10 변환·기사·색인 흐름."""
import io

import pytest

from app.adapters.outbound.embedding.fake import FakeEmbedder
from app.application.ingest.indexing import Indexer
from app.application.ingest.intake import IntakeService
from app.application.ingest.pipeline import IngestPipeline
from app.application.ports.jobs import Job
from tests.unit.fakes import ACTOR, FakeBlobs, FakeConverter, FakeExtractor, FakeFetcher, FakeUow, Store


class BrokenEmbedder:
    model_name = "broken"

    def embed_passages(self, texts):
        raise RuntimeError("no model")


def build(converter=None, fetcher=None, extractor=None, ai=True, embedder=None):
    store, blobs = Store(), FakeBlobs()
    uow = lambda: FakeUow(store)  # noqa: E731
    pipe = IngestPipeline(uow, blobs, converter or FakeConverter(), Indexer(uow, embedder or FakeEmbedder()),
                          fetcher or FakeFetcher(), extractor or FakeExtractor(), ai_available=ai)
    return store, IntakeService(uow, blobs), pipe


def job_of(store, kind, attempts=1):
    j = next(x for x in store.jobs if x["kind"] == kind)
    return Job(j["id"], j["kind"], j["lane"], j["payload"], j["document_id"], attempts)


def upload(intake, name="a.pdf", data=b"%PDF-1.4 x"):
    return intake.upload_file(ACTOR, name, None, io.BytesIO(data))["document"]["id"]


def test_convert_success_indexes_and_enqueues_analyze():
    store, intake, pipe = build()
    doc_id = upload(intake)
    pipe.handle_convert(job_of(store, "convert"))
    d = store.docs[doc_id]
    assert d["status"] == "analyzing" and d["status_detail"] is None
    assert store.texts[doc_id]["converter"] == "fake"
    chunks = store.chunks[doc_id]
    assert chunks[0].ord == 0 and "a.pdf" in chunks[0].text and len(chunks) > 1
    assert all(c.embedding for c in chunks) and store.chunk_model[doc_id] == "fake-hash-8"
    assert doc_id in store.doc_embeddings
    an = [j for j in store.jobs if j["kind"] == "analyze"][0]
    assert an["lane"] == "ai" and an["document_id"] == doc_id and an["payload"]["convert_failed"] is False


def test_no_ai_token_means_waiting_ai():
    store, intake, pipe = build(ai=False)
    doc_id = upload(intake)
    pipe.handle_convert(job_of(store, "convert"))
    assert (store.docs[doc_id]["status"], store.docs[doc_id]["status_detail"]) == ("waiting_ai", "ai.no_token")


def test_conversion_failure_keeps_file_findable_by_name():
    store, intake, pipe = build(converter=FakeConverter(error="convert.hwp_failed"), ai=False)
    doc_id = upload(intake, "한글.hwp", b"\xd0\xcf\x11\xe0abcd")
    pipe.handle_convert(job_of(store, "convert"))
    d = store.docs[doc_id]
    assert (d["status"], d["status_detail"]) == ("convert_failed", "convert.hwp_failed")
    assert [c.ord for c in store.chunks[doc_id]] == [0] and "한글.hwp" in store.chunks[doc_id][0].text
    an = [j for j in store.jobs if j["kind"] == "analyze"][0]
    assert an["payload"]["convert_failed"] and an["payload"]["convert_reason"] == "convert.hwp_failed"


def test_conversion_failure_with_ai_goes_through_analyzing():
    store, intake, pipe = build(converter=FakeConverter(error="convert.timeout"))
    doc_id = upload(intake)
    pipe.handle_convert(job_of(store, "convert"))
    assert (store.docs[doc_id]["status"], store.docs[doc_id]["status_detail"]) == ("analyzing", "convert.timeout")


def test_unsupported_type_never_calls_converter():
    conv = FakeConverter()
    store, intake, pipe = build(converter=conv, ai=False)
    doc_id = upload(intake, "page.html", b"<html></html>")
    pipe.handle_convert(job_of(store, "convert"))
    assert not conv.calls
    assert store.docs[doc_id]["status_detail"] == "convert.unsupported" and store.docs[doc_id]["status"] == "convert_failed"


def test_short_text_gets_quality_note():
    store, intake, pipe = build(converter=FakeConverter(text="짧다"))
    doc_id = upload(intake)
    pipe.handle_convert(job_of(store, "convert"))
    assert store.texts[doc_id]["quality_note"] == "convert.short"


def test_memo_text_becomes_body_without_converter():
    conv = FakeConverter()
    store, intake, pipe = build(converter=conv)
    doc_id = intake.add_memo(ACTOR, "메모", "오늘 회의 내용입니다")["id"]
    pipe.handle_convert(job_of(store, "convert"))
    assert not conv.calls and store.texts[doc_id]["markdown"] == "오늘 회의 내용입니다"
    assert any("회의" in c.text for c in store.chunks[doc_id])


def test_fetch_stores_article_and_title():
    store, intake, pipe = build()
    doc_id = intake.add_url(ACTOR, "https://news.example.com/a")["id"]
    pipe.handle_fetch(job_of(store, "fetch"))
    assert store.docs[doc_id]["title"] == "기사 제목" and store.texts[doc_id]["converter"] == "trafilatura"
    assert store.docs[doc_id]["status"] == "analyzing"


def test_fetch_keeps_locked_title():
    store, intake, pipe = build()
    doc_id = intake.add_url(ACTOR, "https://news.example.com/a")["id"]
    store.docs[doc_id]["title_locked"] = True
    pipe.handle_fetch(job_of(store, "fetch"))
    assert store.docs[doc_id]["title"] == "news.example.com"


def test_fetch_blocked_becomes_convert_failed_with_reason():
    store, intake, pipe = build(fetcher=FakeFetcher(error="fetch.blocked"), ai=False)
    doc_id = intake.add_url(ACTOR, "https://news.example.com/a")["id"]
    pipe.handle_fetch(job_of(store, "fetch"))
    assert (store.docs[doc_id]["status"], store.docs[doc_id]["status_detail"]) == ("convert_failed", "fetch.blocked")


def test_reindex_is_idempotent():
    store, intake, pipe = build()
    doc_id = upload(intake)
    pipe.handle_convert(job_of(store, "convert"))
    first = [(c.ord, c.text) for c in store.chunks[doc_id]]
    pipe.handle_reindex(Job(99, "reindex", "ingest", {"document_id": doc_id, "scope": "all"}, doc_id))
    pipe.handle_reindex(Job(99, "reindex", "ingest", {"document_id": doc_id, "scope": "all"}, doc_id))
    assert [(c.ord, c.text) for c in store.chunks[doc_id]] == first


def test_reindex_meta_rebuilds_only_meta_chunk_with_new_title():
    store, intake, pipe = build()
    doc_id = upload(intake)
    pipe.handle_convert(job_of(store, "convert"))
    body_before = [c for c in store.chunks[doc_id] if c.ord > 0]
    store.docs[doc_id].update(title="새 제목", summary="새 요약", keywords=["키워드"])
    pipe.handle_reindex(Job(5, "reindex", "ingest", {"document_id": doc_id, "scope": "meta"}, doc_id))
    meta = store.chunks[doc_id][0]
    assert "새 제목" in meta.text and "새 요약" in meta.text and "키워드" in meta.text
    assert [c for c in store.chunks[doc_id] if c.ord > 0] == body_before


def test_embedding_failure_still_indexes_keywords():
    store, intake, pipe = build(embedder=BrokenEmbedder())
    doc_id = upload(intake)
    pipe.handle_convert(job_of(store, "convert"))
    assert store.chunks[doc_id] and all(c.embedding is None and c.bigrams for c in store.chunks[doc_id])
    assert store.docs[doc_id]["status"] == "analyzing"


def test_job_for_deleted_document_is_ignored():
    store, intake, pipe = build()
    doc_id = upload(intake)
    j = job_of(store, "convert")
    del store.docs[doc_id]
    pipe.handle_convert(j)
    assert not store.chunks


def test_unexpected_error_on_last_attempt_marks_convert_failed_and_raises():
    class Crash(FakeConverter):
        def convert(self, path, name):
            raise RuntimeError("segfault")

    store, intake, pipe = build(converter=Crash())
    doc_id = upload(intake)
    with pytest.raises(RuntimeError):
        pipe.handle_convert(job_of(store, "convert", attempts=1))
    assert store.docs[doc_id]["status"] == "converting"  # 아직 재시도 남음
    with pytest.raises(RuntimeError):
        pipe.handle_convert(job_of(store, "convert", attempts=3))
    assert (store.docs[doc_id]["status"], store.docs[doc_id]["status_detail"]) == ("convert_failed", "convert.error")
