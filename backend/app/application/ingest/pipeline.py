"""변환 줄의 작업 처리: convert, fetch, reindex (설계 §5.1 5~7)."""
import logging
from collections.abc import Callable

from app.application.audit.writer import SYSTEM_ACTOR, record
from app.application.ingest.indexing import SCOPE_ALL, Indexer
from app.application.ports.ingest import (
    ArticleExtractor, BlobStore, ConversionError, ConversionResult, Converter, FetchError, WebFetcher,
)
from app.application.ports.jobs import KIND_ANALYZE, Job
from app.domain.document_status import MAX_ATTEMPTS, DocumentStatus as S, assert_transition
from app.domain.file_rules import detect_format

log = logging.getLogger("ingest")
SHORT_TEXT_CHARS = 200


class IngestPipeline:
    def __init__(self, uow_factory: Callable, blobs: BlobStore, converter: Converter, indexer: Indexer,
                 fetcher: WebFetcher, extractor: ArticleExtractor, ai_available: bool) -> None:
        self._uow = uow_factory
        self._blobs = blobs
        self._converter = converter
        self._indexer = indexer
        self._fetcher = fetcher
        self._extractor = extractor
        self._ai_available = ai_available

    # --- 작업 처리기 ---
    def handle_convert(self, job: Job) -> None:
        self._guarded(job, self._produce_converted)

    def handle_fetch(self, job: Job) -> None:
        self._guarded(job, self._produce_fetched)

    def handle_reindex(self, job: Job) -> None:
        doc_id = _doc_id(job)
        self._indexer.index(doc_id, job.payload.get("scope", SCOPE_ALL))

    # --- 공통 흐름 ---
    def _guarded(self, job: Job, produce) -> None:
        try:
            self._run(job, produce)
        except Exception:
            if job.attempts >= MAX_ATTEMPTS:  # 마지막 시도도 실패: 자료를 변환 실패로 둔다
                self._finish_failed(_doc_id(job), "convert.error")
            raise

    def _run(self, job: Job, produce) -> None:
        doc_id = _doc_id(job)
        with self._uow() as uow:
            doc = uow.documents.get(doc_id)
            if doc is None:
                return  # 그사이 완전히 지워졌다
            uow.documents.update(doc_id, {"status": S.CONVERTING.value, "status_detail": None})
        failure: str | None = None
        title: str | None = None
        try:
            result, title = produce(doc, job)
        except (ConversionError, FetchError) as exc:
            failure, result = exc.code, None
        with self._uow() as uow:
            fields = {"status": S.INDEXING.value}
            if result is not None:
                uow.document_texts.upsert(doc_id, result.markdown, result.converter, result.quality_note)
                if title and not doc["title_locked"]:
                    fields["title"] = title
            else:
                fields["status_detail"] = failure
            uow.documents.update(doc_id, fields)
        self._indexer.index(doc_id, SCOPE_ALL)
        self._finish(doc_id, failure, job.payload.get("analyze", True) is not False)

    def _finish(self, doc_id: int, failure: str | None, analyze: bool = True) -> None:
        with self._uow() as uow:
            doc = uow.documents.get(doc_id)
            if doc is None:
                return
            if not analyze:  # 가져온 이력(FR114): AI 정리를 넣지 않고 끝낸다. 토큰이 없어 기다리는 waiting_ai 와는 다르다
                new, detail = (S.DONE, None) if failure is None else (S.CONVERT_FAILED, failure)
                assert_transition(S(doc["status"]), new)
                uow.documents.update(doc_id, {"status": new.value, "status_detail": detail})
                record(uow, SYSTEM_ACTOR, "document.converted", doc, {"failure": failure})
                return
            if failure is None:
                new, detail = (S.ANALYZING, None) if self._ai_available else (S.WAITING_AI, "ai.no_token")
            else:
                new, detail = (S.ANALYZING, failure) if self._ai_available else (S.CONVERT_FAILED, failure)
            assert_transition(S(doc["status"]), new)
            uow.documents.update(doc_id, {"status": new.value, "status_detail": detail})
            uow.jobs.enqueue(
                KIND_ANALYZE, "ai",
                {"document_id": doc_id, "convert_failed": failure is not None, "convert_reason": failure},
                document_id=doc_id, requested_by=doc["uploaded_by"],
            )
            record(uow, SYSTEM_ACTOR, "document.converted", doc, {"failure": failure})

    def _finish_failed(self, doc_id: int, code: str) -> None:
        try:  # 포기하기 전에 메타 조각(파일 이름)을 만들어 이름으로는 찾히게 한다(FR03)
            self._indexer.index(doc_id, SCOPE_ALL)
        except Exception:
            log.exception("indexing before convert_failed failed: document %s", doc_id)
        with self._uow() as uow:
            if uow.documents.get(doc_id) is not None:
                uow.documents.update(doc_id, {"status": S.CONVERT_FAILED.value, "status_detail": code})

    # --- 본문 만들기 ---
    def _produce_converted(self, doc: dict, job: Job) -> tuple[ConversionResult, str | None]:
        if doc["kind"] == "memo":
            text = job.payload.get("text")
            if text is None:
                with self._uow() as uow:
                    row = uow.document_texts.get(doc["id"])
                text = row["markdown"] if row else ""
            return ConversionResult(text, "memo"), None
        name = doc["original_name"] or ""
        path = self._blobs.path(doc["content_hash"])
        if detect_format(name, self._blobs.head(doc["content_hash"])) is None:
            raise ConversionError("convert.unsupported")
        result = self._converter.convert(path, name)
        if result.markdown.strip() and len(result.markdown.strip()) < SHORT_TEXT_CHARS and not result.quality_note:
            result = ConversionResult(result.markdown, result.converter, "convert.short")
        return result, None

    def _produce_fetched(self, doc: dict, job: Job) -> tuple[ConversionResult, str | None]:
        url = job.payload.get("url") or doc["source_url"]
        page = self._fetcher.fetch(url)
        article = self._extractor.extract(page.html, page.final_url)
        if not article.markdown.strip():
            raise FetchError("fetch.empty")
        return ConversionResult(article.markdown, "trafilatura"), article.title


def _doc_id(job: Job) -> int:
    return job.document_id or int(job.payload["document_id"])
