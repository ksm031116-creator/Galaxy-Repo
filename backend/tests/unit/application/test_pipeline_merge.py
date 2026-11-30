"""두 작업 줄을 합칠 때 더한 변환 줄 규칙: 포기한 자료도 이름으로 찾히고, 제목만 있는 글도 색인된다."""
import pytest

from app.adapters.outbound.embedding.fake import FakeEmbedder
from app.application.ingest.indexing import Indexer
from tests.unit.application.test_pipeline import build, job_of, upload
from tests.unit.fakes import FakeConverter, FakeUow


def test_giving_up_after_a_crash_still_leaves_the_meta_chunk():
    class Crash(FakeConverter):
        def convert(self, path, name):
            raise RuntimeError("segfault")

    store, intake, pipe = build(converter=Crash())
    doc_id = upload(intake, name="보고서.pdf")
    with pytest.raises(RuntimeError):
        pipe.handle_convert(job_of(store, "convert", attempts=3))
    assert store.docs[doc_id]["status"] == "convert_failed"
    assert [c.ord for c in store.chunks[doc_id]] == [0] and "보고서.pdf" in store.chunks[doc_id][0].text


def test_heading_words_are_indexed_and_heading_only_sections_kept():
    store, intake, pipe = build()
    doc_id = upload(intake, name="a.md", data=b"# x")
    with FakeUow(store) as uow:
        uow.document_texts.upsert(doc_id, "# 은하수장\n\n본문 한 줄\n\n## 빈제목\n", "test", None)
    embedder = FakeEmbedder()
    Indexer(lambda: FakeUow(store), embedder).index(doc_id)
    body = [c for c in store.chunks[doc_id] if c.ord >= 1]
    first = body[0]
    assert first.text == "본문 한 줄" and "은하수장" not in first.text
    assert any(g.startswith("␣은") for g in first.bigrams) and "하수" in first.bigrams
    empty = [c for c in body if c.text == ""]
    assert empty and "빈제" in empty[0].bigrams  # 본문 없는 제목도 찾힌다
