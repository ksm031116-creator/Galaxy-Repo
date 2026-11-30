"""논문 주소 넣기와 `paper_fetch` 작업 (FR80~82, NFR11, 설계 §4.2).

무료 공개본만 받는다. 로그인·결제 장벽을 넘는 일, 미러 사이트는 쓰지 않는다. 바깥 서비스는 모두 포트 뒤에 있다.
"""
import logging
from collections.abc import Callable

from app.application.audit.writer import SYSTEM_ACTOR, Actor, record
from app.application.documents.views import summary_view
from app.application.errors import AppError
from app.application.ingest.indexing import SCOPE_ALL, Indexer
from app.application.ports.ingest import BlobStore, FetchError, TooLarge, WebFetcher
from app.application.ports.jobs import KIND_ANALYZE, KIND_CONVERT, Job
from app.application.ports.papers import KIND_PAPER_FETCH, CatalogError, PaperCatalog, PdfDownloader
from app.domain.document_status import MAX_ATTEMPTS, DocumentStatus as S, assert_transition
from app.domain.file_rules import MAX_UPLOAD_BYTES
from app.domain.paper_ids import (
    PaperRef, arxiv_doi, arxiv_pdf_url, extract_meta_tags, normalize_input, parse_paper_url, ref_from_meta,
)
from app.domain.paper_records import PaperInfo, info_markdown, is_pdf, merge_info, paper_file_name
from app.domain.url_safety import check_url_syntax

log = logging.getLogger("papers")
NO_OPEN_ACCESS = "paper.no_open_access"
NOT_FOUND = "paper.not_found"
TOO_LARGE = "paper.pdf_too_large"
SOURCE_UNAVAILABLE = "paper.source_unavailable"


class _Unavailable(Exception):
    """조회 서비스가 일시적으로 안 된다. 작업을 다시 시도하게 한다."""


class PaperIntake:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def add(self, actor: Actor, text: str) -> dict:
        url = normalize_input(text)
        code = check_url_syntax(url)
        if code:
            raise AppError(code)
        ref = parse_paper_url(url)
        title = ref.arxiv_id or ref.doi or url.split("//", 1)[1].split("/", 1)[0].split("?", 1)[0]
        with self._uow() as uow:
            doc_id = uow.documents.add(kind="paper", original_name=None, source_url=url, content_hash=None, mime=None,
                                       size_bytes=None, title=title, uploaded_by=actor.account_id)
            doc = uow.documents.get(doc_id)
            record(uow, actor, "document.created", doc, {"kind": "paper", "url": url})
            uow.jobs.enqueue(KIND_PAPER_FETCH, "ingest", {"document_id": doc_id, "url": url}, document_id=doc_id,
                             requested_by=actor.account_id)
        return summary_view(doc)


class PaperFetchService:
    def __init__(self, uow_factory: Callable, blobs: BlobStore, catalog: PaperCatalog, downloader: PdfDownloader,
                 fetcher: WebFetcher, indexer: Indexer, ai_available: bool) -> None:
        self._uow = uow_factory
        self._blobs = blobs
        self._catalog = catalog
        self._downloader = downloader
        self._fetcher = fetcher
        self._indexer = indexer
        self._ai_available = ai_available

    def handle_paper_fetch(self, job: Job) -> None:
        doc_id = job.document_id or int(job.payload["document_id"])
        with self._uow() as uow:
            doc = uow.documents.get(doc_id)
            if doc is None:
                return
            uow.documents.update(doc_id, {"status": S.CONVERTING.value, "status_detail": None})
        url = job.payload.get("url") or doc["source_url"]
        try:
            self._run(doc, url)
        except _Unavailable:
            if job.attempts < MAX_ATTEMPTS:
                raise RuntimeError(SOURCE_UNAVAILABLE) from None  # 줄이 30초, 2분 뒤에 다시 한다
            self._metadata_only(doc, None, url, SOURCE_UNAVAILABLE)
        except Exception:
            if job.attempts >= MAX_ATTEMPTS:
                with self._uow() as uow:
                    if uow.documents.get(doc_id) is not None:
                        uow.documents.update(doc_id, {"status": S.CONVERT_FAILED.value, "status_detail": "convert.error"})
            raise

    # --- 흐름 ---
    def _run(self, doc: dict, url: str) -> None:
        ref = parse_paper_url(url)
        if not ref.has_identifier:  # 소개 페이지: 메타 태그에서 식별자를 찾는다
            try:
                page = self._fetcher.fetch(url)
            except FetchError as exc:
                return self._metadata_only(doc, None, url, exc.code)
            ref = ref_from_meta(extract_meta_tags(page.html))
        info = self._lookup(ref, url)
        if info is None:
            return self._metadata_only(doc, None, url, NOT_FOUND)
        too_large = False
        for candidate in self._candidates(info, ref):
            try:
                received, final_url = self._download(candidate)
            except TooLarge:
                too_large = True
                continue
            except FetchError as exc:
                if exc.code == "fetch.timeout":
                    raise _Unavailable() from exc
                too_large = too_large or exc.code == "fetch.too_large"
                continue
            if received is not None:
                return self._store(doc, info, url, received, final_url)
        self._metadata_only(doc, info, url, TOO_LARGE if too_large else NO_OPEN_ACCESS)

    def _lookup(self, ref: PaperRef, url: str) -> PaperInfo | None:
        info: PaperInfo | None = None
        errors = 0

        def attempt(call) -> None:
            nonlocal info, errors
            try:
                info = merge_info(info, call())
            except CatalogError:
                errors += 1

        def done() -> bool:
            return info is not None and bool(info.pdf_url)

        if ref.arxiv_id:
            attempt(lambda: self._catalog.arxiv(ref.arxiv_id))
        doi = ref.doi or (info.doi if info else None) or (arxiv_doi(ref.arxiv_id) if ref.arxiv_id else None)
        if not done() and doi:
            attempt(lambda: self._catalog.openalex(doi))
        doi = doi or (info.doi if info else None)
        identifier = f"DOI:{doi}" if doi else f"ARXIV:{ref.arxiv_id}" if ref.arxiv_id else None
        if not done() and identifier:
            attempt(lambda: self._catalog.semantic_scholar(identifier))
        if info is None and ref.title:  # 데이터베이스에는 없지만 페이지가 제목을 알려 준다
            info = PaperInfo(title=ref.title, authors=ref.authors, year=ref.year, venue=ref.venue, doi=ref.doi,
                             arxiv_id=ref.arxiv_id, source="landing")
        if info is None and errors:
            raise _Unavailable()
        if info is None:
            return None
        landing = info.landing_url or (f"https://arxiv.org/abs/{info.arxiv_id}" if info.arxiv_id else url)
        return merge_info(info, PaperInfo(doi=ref.doi, arxiv_id=ref.arxiv_id, landing_url=landing))

    @staticmethod
    def _candidates(info: PaperInfo, ref: PaperRef) -> list[str]:
        urls: list[str] = []
        if info.pdf_url:
            urls.append(arxiv_pdf_url(info.arxiv_id, ref.arxiv_version)
                        if info.source == "arxiv" and info.arxiv_id and ref.arxiv_version else info.pdf_url)
        if info.open_access and ref.pdf_url:  # 페이지의 PDF 주소는 무료 공개본이라고 확인된 경우에만 쓴다
            urls.append(ref.pdf_url)
        return list(dict.fromkeys(urls))

    def _download(self, url: str):
        """(받은 파일, 최종 주소). PDF 가 아니면 (None, 주소)."""
        pdf = self._downloader.download(url, MAX_UPLOAD_BYTES)
        try:
            if not is_pdf(pdf.file.read(5)):
                return None, pdf.final_url
            pdf.file.seek(0)
            return self._blobs.receive(pdf.file, MAX_UPLOAD_BYTES), pdf.final_url
        finally:
            pdf.file.close()

    # --- 저장 ---
    def _store(self, doc: dict, info: PaperInfo, url: str, received, final_url: str) -> None:
        doc_id = doc["id"]
        with self._uow() as uow:
            existing = uow.documents.find_by_hash(received.sha256)
            if existing is not None and existing["id"] != doc_id:  # 같은 파일: 새 자료 대신 기존 자료에 정보를 붙인다
                self._blobs.discard(received)
                uow.papers.upsert(existing["id"], info, pdf_url=final_url)
                uow.documents.delete_permanently(doc_id)
                record(uow, SYSTEM_ACTOR, "paper.merged", existing,
                       {"placeholder_id": doc_id, "url": url, "in_trash": existing["deleted_at"] is not None})
                return
        self._blobs.commit(received)
        with self._uow() as uow:
            uow.papers.attach_original(doc_id, received.sha256, paper_file_name(info), "application/pdf", received.size)
            uow.papers.upsert(doc_id, info, pdf_url=final_url)
            fields = {"status": S.QUEUED.value, "status_detail": None}
            if info.title and not doc["title_locked"]:
                fields["title"] = info.title
            uow.documents.update(doc_id, fields)
            uow.jobs.enqueue(KIND_CONVERT, "ingest", {"document_id": doc_id}, document_id=doc_id,
                             requested_by=doc["uploaded_by"])
            record(uow, SYSTEM_ACTOR, "paper.fetched", doc, {"source": info.source, "pdf_url": final_url})

    def _metadata_only(self, doc: dict, info: PaperInfo | None, url: str, failure: str) -> None:
        """PDF 없이 끝낸다. 정보가 있으면 정보와 초록을 본문으로 두어 검색되게 한다."""
        doc_id = doc["id"]
        with self._uow() as uow:
            fields = {"status": S.INDEXING.value}
            if info is not None:
                uow.papers.upsert(doc_id, info, pdf_url=None)
                uow.document_texts.upsert(doc_id, info_markdown(info, url), "paper-metadata", None)
                if info.title and not doc["title_locked"]:
                    fields["title"] = info.title
            uow.documents.update(doc_id, fields)
        self._indexer.index(doc_id, SCOPE_ALL)
        with self._uow() as uow:
            current = uow.documents.get(doc_id)
            if current is None:
                return
            new, detail = (S.ANALYZING, failure) if self._ai_available else (S.CONVERT_FAILED, failure)
            assert_transition(S(current["status"]), new)
            uow.documents.update(doc_id, {"status": new.value, "status_detail": detail})
            uow.jobs.enqueue(KIND_ANALYZE, "ai",
                             {"document_id": doc_id, "convert_failed": True, "convert_reason": failure},
                             document_id=doc_id, requested_by=current["uploaded_by"])
            record(uow, SYSTEM_ACTOR, "paper.metadata_only", current, {"reason": failure})
