"""자료 넣기: 파일, 기사 주소, 메모 (설계 §5.1 1~3, §4.2). 자료 줄·로그·첫 작업을 한 묶음으로 만든다."""
import mimetypes
from collections.abc import Callable
from datetime import datetime, timezone
from typing import BinaryIO

from app.application.audit.writer import Actor, record
from app.application.documents.views import summary_view
from app.application.errors import AppError
from app.application.ingest.import_mark import (
    MAX_DEPTH_KEY, audit_detail, convert_payload, create_root, resolve_import_mark, resolve_root_and_title,
)
from app.application.ports.ingest import BlobStore, TooLarge
from app.application.ports.jobs import KIND_CONVERT, KIND_FETCH
from app.domain.category_path import clamp_max_depth
from app.domain.category_root import format_path
from app.domain.file_rules import MAX_UPLOAD_BYTES, sanitize_file_name, title_from_name
from app.domain.url_safety import check_url_syntax

MEMO_TITLE_CHARS = 40


class IntakeService:
    def __init__(self, uow_factory: Callable, blobs: BlobStore, max_bytes: int = MAX_UPLOAD_BYTES,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self._uow = uow_factory
        self._blobs = blobs
        self._max = max_bytes
        self._clock = clock

    def upload_files(self, actor: Actor, files: list[tuple[str, str | None, BinaryIO]],
                     authored_at: str | None = None, note: str | None = None, analyze: str | None = None,
                     category_root: str | None = None, title: str | None = None) -> list[dict]:
        """파일 여러 개를 차례로 올린다. 제목(FR117)은 파일 하나일 때만 줄 수 있다(아니면 400, 아무것도 저장하지 않는다)."""
        if title is not None and title.strip() and len(files) > 1:
            resolve_root_and_title(actor, self._uow, None, title)  # 팀원이면 먼저 403
            raise AppError("request.invalid", {"field": "title"})
        return [self.upload_file(actor, name, mime, stream, authored_at, note, analyze, category_root, title)
                for name, mime, stream in files]

    def upload_file(self, actor: Actor, file_name: str, mime: str | None, stream: BinaryIO,
                    authored_at: str | None = None, note: str | None = None, analyze: str | None = None,
                    category_root: str | None = None, title: str | None = None) -> dict:
        """UploadResult 를 돌려준다. 이 함수는 파일 하나만 다룬다.

        `authored_at`·`note`·`analyze` 는 가져온 이력(FR114), `category_root`·`title` 은 분류 뿌리와 제목(FR116, FR117)이다.
        소유자만 줄 수 있고, 틀리면 아무것도 저장하기 전에 거절한다. 이미 있는 자료에는 아무것도 바꾸지 않는다.
        """
        mark = resolve_import_mark(actor, authored_at, note, analyze, self._clock())
        extra = resolve_root_and_title(actor, self._uow, category_root, title)
        name = sanitize_file_name(file_name)
        try:
            received = self._blobs.receive(stream, self._max)
        except TooLarge:
            return _result(name, "rejected", None, "upload.too_large")
        if received.size == 0:
            self._blobs.discard(received)
            return _result(name, "rejected", None, "upload.empty")
        with self._uow() as uow:
            existing = uow.documents.find_by_hash(received.sha256)
        if existing is not None:
            self._blobs.discard(received)
            return _existing_result(name, existing)
        self._blobs.commit(received)  # 지문 이름으로 바꾼다. 같은 내용이면 같은 파일이다
        guessed = mimetypes.guess_type(name)[0]
        with self._uow() as uow:
            doc_id = uow.documents.add(
                kind="file", original_name=name, source_url=None, content_hash=received.sha256,
                mime=(mime if mime and mime != "application/octet-stream" else guessed) or "application/octet-stream",
                size_bytes=received.size, title=extra.title or title_from_name(name), uploaded_by=actor.account_id,
            )
            if doc_id is None:  # 동시에 같은 파일이 들어왔다: 오류가 아니라 "이미 있음"
                uow.rollback()
                doc = None
            else:
                detail = {}
                if extra.root_path is not None:  # 올리자마자 뿌리에 둔다. 잠그지 않아야 AI 가 뿌리 안에서 더 옮길 수 있다
                    root_id = create_root(uow, actor, extra.root_path, clamp_max_depth(
                        uow.analysis_store.get_setting(MAX_DEPTH_KEY)))
                    uow.documents.update(doc_id, {"category_root_id": root_id, "category_id": root_id})
                    detail["category_root"] = format_path(extra.root_path)
                doc = uow.documents.get(doc_id)
                record(uow, actor, "document.created", doc,
                       {"kind": "file", "size_bytes": received.size, **audit_detail(mark), **detail})
                if mark is not None and mark.has_mark:
                    uow.change_marks.add(doc_id, 0, mark.authored_at, mark.note)
                uow.jobs.enqueue(KIND_CONVERT, "ingest", convert_payload(doc_id, mark), document_id=doc_id,
                                 requested_by=actor.account_id)
        if doc is None:
            with self._uow() as uow:
                return _existing_result(name, uow.documents.find_by_hash(received.sha256))
        return _result(name, "created", doc, None)

    def add_url(self, actor: Actor, url: str) -> dict:
        url = (url or "").strip()
        code = check_url_syntax(url)
        if code:
            raise AppError(code)
        host = url.split("//", 1)[1].split("/", 1)[0].split("?", 1)[0]
        with self._uow() as uow:
            doc_id = uow.documents.add(kind="url", original_name=None, source_url=url, content_hash=None, mime=None,
                                       size_bytes=None, title=host, uploaded_by=actor.account_id)
            doc = uow.documents.get(doc_id)
            record(uow, actor, "document.created", doc, {"kind": "url", "url": url})
            uow.jobs.enqueue(KIND_FETCH, "ingest", {"document_id": doc_id, "url": url}, document_id=doc_id,
                             requested_by=actor.account_id)
        return summary_view(doc)

    def add_memo(self, actor: Actor, title: str | None, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            raise AppError("memo.empty")
        title = (title or "").strip() or text.splitlines()[0].strip()[:MEMO_TITLE_CHARS]
        with self._uow() as uow:
            doc_id = uow.documents.add(kind="memo", original_name=None, source_url=None, content_hash=None,
                                       mime="text/plain", size_bytes=len(text.encode()), title=title,
                                       uploaded_by=actor.account_id)
            doc = uow.documents.get(doc_id)
            record(uow, actor, "document.created", doc, {"kind": "memo"})
            uow.jobs.enqueue(KIND_CONVERT, "ingest", {"document_id": doc_id, "text": text}, document_id=doc_id,
                             requested_by=actor.account_id)
        return summary_view(doc)


def _result(name: str, result: str, doc: dict | None, error_code: str | None) -> dict:
    return {"file_name": name, "result": result, "document": summary_view(doc) if doc else None,
            "error_code": error_code}


def _existing_result(name: str, doc: dict) -> dict:
    return _result(name, "in_trash" if doc["deleted_at"] else "duplicate", doc, None)
