"""FR80~82, NFR11 논문 넣기와 paper_fetch 작업. 조회 응답은 손으로 쓴 예이며 실제 서비스는 부르지 않는다."""
import io

import pytest

from app.application.errors import AppError
from app.application.papers.service import PaperFetchService, PaperIntake
from app.application.ports.ingest import FetchError
from app.application.ports.jobs import Job
from app.application.ports.papers import CatalogError
from app.domain.paper_records import PaperInfo
from tests.unit.fakes import ACTOR, FakeBlobs, Store
from tests.unit.fakes_lane import FakeCatalog, FakeDownloader, FakeIndexer, FakePageFetcher, LaneUow

PDF = b"%PDF-1.7\n" + b"x" * 200
ARXIV = PaperInfo(title="Sample Paper", authors=("Alice Kim",), year=2024, venue="arXiv", doi="10.1000/s",
                  arxiv_id="2401.00001", landing_url="https://arxiv.org/abs/2401.00001",
                  pdf_url="https://arxiv.org/pdf/2401.00001", open_access=True, abstract="We study.", source="arxiv")
CLOSED = PaperInfo(title="Closed Paper", authors=("Bob",), year=2020, doi="10.1000/c", source="openalex")


class Env:
    def __init__(self, ai=False, **kw):
        self.store, self.blobs, self.indexer = Store(), FakeBlobs(), FakeIndexer()
        uow = lambda: LaneUow(self.store)  # noqa: E731
        self.catalog = kw.get("catalog") or FakeCatalog()
        self.downloader = kw.get("downloader") or FakeDownloader()
        self.pages = kw.get("pages") or FakePageFetcher()
        self.intake = PaperIntake(uow)
        self.svc = PaperFetchService(uow, self.blobs, self.catalog, self.downloader, self.pages, self.indexer, ai)

    def add(self, url):
        d = self.intake.add(ACTOR, url)
        return d["id"], url

    def run(self, doc_id, url, attempts=1):
        self.svc.handle_paper_fetch(Job(1, "paper_fetch", "ingest", {"document_id": doc_id, "url": url}, doc_id, attempts))
        return self.store.docs.get(doc_id)

    def jobs(self, kind):
        return [j for j in self.store.jobs if j["kind"] == kind]


# --- 넣기 ---
@pytest.mark.parametrize("text,stored", [
    ("https://arxiv.org/abs/2401.00001", "https://arxiv.org/abs/2401.00001"),
    ("doi:10.1000/xyz", "https://doi.org/10.1000/xyz"),
    ("10.1000/xyz", "https://doi.org/10.1000/xyz"),
    ("https://example.com/paper-landing", "https://example.com/paper-landing"),
])
def test_intake_creates_paper_document_and_job(text, stored):
    e = Env()
    doc_id, _ = e.add(text)
    d = e.store.docs[doc_id]
    assert d["kind"] == "paper" and d["source_url"] == stored and d["status"] == "queued"
    assert [(j["kind"], j["lane"], j["payload"]["url"]) for j in e.jobs("paper_fetch")] == [("paper_fetch", "ingest", stored)]
    assert e.store.audit[-1]["action"] == "document.created"


@pytest.mark.parametrize("bad,code", [("", "url.invalid"), ("not a url", "url.invalid"), ("ftp://x.org/a", "url.invalid"),
                                      ("http://127.0.0.1/x", "url.blocked"), ("http://localhost/x", "url.blocked"),
                                      ("http://10.0.0.5/a", "url.blocked")])
def test_intake_rejects_bad_or_private_urls(bad, code):
    e = Env()
    with pytest.raises(AppError) as exc:
        e.intake.add(ACTOR, bad)
    assert exc.value.code == code and not e.store.docs


# --- 성공 ---
def test_arxiv_found_downloads_stores_and_queues_convert():
    e = Env(catalog=FakeCatalog(arxiv=ARXIV), downloader=FakeDownloader({"https://arxiv.org/pdf/2401.00001": PDF}))
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    d = e.run(i, url)
    assert d["status"] == "queued" and d["title"] == "Sample Paper" and d["original_name"] == "arXiv-2401.00001.pdf"
    assert d["content_hash"] in e.blobs.files and d["mime"] == "application/pdf" and d["size_bytes"] == len(PDF)
    assert e.store.papers[i]["arxiv_id"] == "2401.00001" and e.store.papers[i]["open_access"] is True
    assert [j["payload"] for j in e.jobs("convert")] == [{"document_id": i}]
    assert e.catalog.calls == [("arxiv", "2401.00001")]  # 무료 공개본을 찾았으니 다른 서비스는 부르지 않는다


def test_arxiv_version_in_url_downloads_that_version():
    e = Env(catalog=FakeCatalog(arxiv=ARXIV), downloader=FakeDownloader({"https://arxiv.org/pdf/2401.00001v2": PDF}))
    i, url = e.add("https://arxiv.org/abs/2401.00001v2")
    assert e.run(i, url)["status"] == "queued" and e.downloader.urls == ["https://arxiv.org/pdf/2401.00001v2"]


def test_doi_goes_to_openalex_first_when_no_arxiv():
    oa = PaperInfo(title="OA Paper", doi="10.1000/s", pdf_url="https://repo.example/p.pdf", open_access=True,
                   license="cc-by", source="openalex")
    e = Env(catalog=FakeCatalog(openalex=oa), downloader=FakeDownloader({"https://repo.example/p.pdf": PDF}))
    i, url = e.add("doi:10.1000/S")
    d = e.run(i, url)
    assert d["status"] == "queued" and e.store.papers[i]["license"] == "cc-by"
    assert e.catalog.calls == [("openalex", "10.1000/s")]
    assert d["original_name"] == "10.1000_s.pdf"


def test_falls_back_to_semantic_scholar_when_openalex_has_no_pdf():
    s2 = PaperInfo(title="S2", doi="10.1000/s", pdf_url="https://s2.example/p.pdf", open_access=True, source="semantic_scholar")
    e = Env(catalog=FakeCatalog(openalex=CLOSED, s2=s2), downloader=FakeDownloader({"https://s2.example/p.pdf": PDF}))
    i, url = e.add("https://doi.org/10.1000/s")
    d = e.run(i, url)
    assert d["status"] == "queued" and d["title"] == "Closed Paper"  # 먼저 찾은 쪽의 정보가 앞선다
    assert [c[0] for c in e.catalog.calls] == ["openalex", "s2"] and e.catalog.calls[1][1] == "DOI:10.1000/s"


def test_rate_limited_source_is_skipped():
    s2 = PaperInfo(title="S2", doi="10.1000/s", pdf_url="https://s2.example/p.pdf", open_access=True)
    e = Env(catalog=FakeCatalog(openalex=CatalogError("paper.rate_limited"), s2=s2),
            downloader=FakeDownloader({"https://s2.example/p.pdf": PDF}))
    i, url = e.add("https://doi.org/10.1000/s")
    assert e.run(i, url)["status"] == "queued"


def test_landing_page_meta_tags_give_identifier_and_pdf_hint():
    html = ('<meta name="citation_doi" content="10.1000/land"><meta name="citation_title" content="Landing">'
            '<meta name="citation_pdf_url" content="https://pub.example/land.pdf">')
    oa = PaperInfo(title="Landing", doi="10.1000/land", open_access=True, source="openalex")  # 공개본이지만 위치는 모른다
    e = Env(catalog=FakeCatalog(openalex=oa, s2=None), pages=FakePageFetcher(html),
            downloader=FakeDownloader({"https://pub.example/land.pdf": PDF}))
    i, url = e.add("https://pub.example/article/1")
    d = e.run(i, url)
    assert d["status"] == "queued" and e.pages.urls == [url] and e.catalog.calls[0] == ("openalex", "10.1000/land")


def test_landing_pdf_hint_is_ignored_when_not_open_access():
    html = '<meta name="citation_doi" content="10.1000/land"><meta name="citation_pdf_url" content="https://pub.example/paywall.pdf">'
    e = Env(catalog=FakeCatalog(openalex=CLOSED, s2=None), pages=FakePageFetcher(html),
            downloader=FakeDownloader({"https://pub.example/paywall.pdf": PDF}))
    i, url = e.add("https://pub.example/article/1")
    d = e.run(i, url)
    assert d["status_detail"] == "paper.no_open_access" and e.downloader.urls == []


# --- 공개본 없음 / 못 찾음 ---
def test_no_open_access_keeps_metadata_only():
    e = Env(catalog=FakeCatalog(openalex=CLOSED, s2=None))
    i, url = e.add("https://doi.org/10.1000/c")
    d = e.run(i, url)
    assert d["status"] == "convert_failed" and d["status_detail"] == "paper.no_open_access" and d["content_hash"] is None
    assert e.store.papers[i]["open_access"] is False and e.store.papers[i]["pdf_url"] is None
    assert "Closed Paper" in e.store.texts[i]["markdown"] and e.indexer.calls == [(i, "all")]
    assert not e.jobs("convert") and e.downloader.urls == []


def test_no_open_access_with_ai_goes_to_analysis_as_failed_conversion():
    e = Env(ai=True, catalog=FakeCatalog(openalex=CLOSED, s2=None))
    i, url = e.add("https://doi.org/10.1000/c")
    d = e.run(i, url)
    assert d["status"] == "analyzing" and d["status_detail"] == "paper.no_open_access"
    assert e.jobs("analyze")[0]["payload"]["convert_reason"] == "paper.no_open_access"


def test_nothing_found_is_not_found():
    e = Env(catalog=FakeCatalog(arxiv=None, openalex=None, s2=None))
    i, url = e.add("https://arxiv.org/abs/2401.99999")
    d = e.run(i, url)
    assert d["status"] == "convert_failed" and d["status_detail"] == "paper.not_found" and i not in e.store.papers
    assert e.indexer.calls == [(i, "all")]


def test_landing_page_without_identifier_or_title_is_not_found():
    e = Env(pages=FakePageFetcher("<html>nothing</html>"))
    i, url = e.add("https://pub.example/x")
    assert e.run(i, url)["status_detail"] == "paper.not_found" and e.catalog.calls == []


def test_landing_page_with_title_only_keeps_title_as_metadata():
    e = Env(pages=FakePageFetcher('<meta name="citation_title" content="Only Title">'))
    i, url = e.add("https://pub.example/x")
    d = e.run(i, url)
    assert d["status_detail"] == "paper.no_open_access" and d["title"] == "Only Title" and e.store.papers[i]["title"] == "Only Title"


def test_landing_page_blocked_by_safety_check():
    e = Env(pages=FakePageFetcher(error="fetch.blocked"))
    i, url = e.add("https://pub.example/x")
    assert e.run(i, url)["status_detail"] == "fetch.blocked"


# --- 서비스 장애 ---
def test_all_sources_unavailable_retries_then_gives_up():
    err = CatalogError("paper.rate_limited")
    e = Env(catalog=FakeCatalog(arxiv=err, openalex=err, s2=err))
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    with pytest.raises(RuntimeError):
        e.run(i, url, attempts=1)
    assert e.store.docs[i]["status"] == "converting"  # 줄이 다시 시도한다
    d = e.run(i, url, attempts=3)
    assert d["status"] == "convert_failed" and d["status_detail"] == "paper.source_unavailable"


def test_unavailable_source_but_answer_from_another_is_fine():
    e = Env(catalog=FakeCatalog(arxiv=CatalogError("x"), openalex=CLOSED, s2=None))
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    assert e.run(i, url)["status_detail"] == "paper.no_open_access"


# --- 내려받기 실패 ---
@pytest.mark.parametrize("answer,detail", [
    (b"<html>login please</html>", "paper.no_open_access"),  # PDF 가 아니다
    (FetchError("fetch.blocked"), "paper.no_open_access"),  # 내부 주소로 넘겨주기
    (FetchError("fetch.failed", "http 403"), "paper.no_open_access"),
    (FetchError("fetch.too_large"), "paper.pdf_too_large"),
])
def test_download_problems_leave_metadata_only(answer, detail):
    e = Env(catalog=FakeCatalog(arxiv=ARXIV), downloader=FakeDownloader({"https://arxiv.org/pdf/2401.00001": answer}))
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    d = e.run(i, url)
    assert d["status_detail"] == detail and d["content_hash"] is None and not e.blobs.files
    assert e.store.papers[i]["title"] == "Sample Paper" and "We study." in e.store.texts[i]["markdown"]


def test_download_timeout_is_retried():
    e = Env(catalog=FakeCatalog(arxiv=ARXIV), downloader=FakeDownloader({"https://arxiv.org/pdf/2401.00001": FetchError("fetch.timeout")}))
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    with pytest.raises(RuntimeError):
        e.run(i, url)


def test_oversize_body_stops_at_the_blob_limit():
    class Big(io.BytesIO):
        pass

    e = Env(catalog=FakeCatalog(arxiv=ARXIV), downloader=FakeDownloader({"https://arxiv.org/pdf/2401.00001": PDF}))
    e.blobs.receive = lambda stream, limit: (_ for _ in ()).throw(__import__("app.application.ports.ingest", fromlist=["TooLarge"]).TooLarge())
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    assert e.run(i, url)["status_detail"] == "paper.pdf_too_large"


# --- 같은 파일 ---
def test_duplicate_pdf_attaches_paper_to_existing_document():
    e = Env(catalog=FakeCatalog(arxiv=ARXIV), downloader=FakeDownloader({"https://arxiv.org/pdf/2401.00001": PDF}))
    # 같은 PDF 를 이미 직접 올려 둔 상태
    from app.application.ingest.intake import IntakeService
    up = IntakeService(lambda: LaneUow(e.store), e.blobs).upload_file(ACTOR, "mine.pdf", None, io.BytesIO(PDF))
    existing = up["document"]["id"]
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    assert e.run(i, url) is None  # 자리 표시용 새 자료는 지워진다
    assert e.store.papers[existing]["arxiv_id"] == "2401.00001" and existing in e.store.docs
    assert e.store.audit[-1]["action"] == "paper.merged" and e.store.audit[-1]["detail"]["placeholder_id"] == i
    assert len(e.jobs("convert")) == 1  # 올릴 때 하나뿐, 새 convert 는 없다


def test_document_deleted_meanwhile_is_ignored():
    e = Env()
    i, url = e.add("https://arxiv.org/abs/2401.00001")
    del e.store.docs[i]
    e.run(i, url)
    assert e.catalog.calls == []
