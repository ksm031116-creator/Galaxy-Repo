"""새 버전 올리기와 변경 시점의 원본 내려받기 (FR103). 새 버전은 새 자료가 아니라 같은 자료의 다음 변경이다."""
import mimetypes
from collections.abc import Callable
from typing import BinaryIO

from app.application.audit.writer import Actor, record
from app.application.documents.views import detail_view
from app.application.errors import AppError
from app.application.ports.ingest import BlobStore, TooLarge
from app.application.ports.jobs import KIND_CONVERT
from app.application.yggdrasil.queries import commits_of, find_commit
from app.domain.commits import original_of
from app.domain.document_status import DocumentStatus as S
from app.domain.file_rules import MAX_UPLOAD_BYTES, sanitize_file_name
from app.domain.versions import snapshot_of

_REVISABLE = {S.DONE.value, S.AI_FAILED.value, S.CONVERT_FAILED.value, S.WAITING_AI.value}


class RevisionService:
    def __init__(self, uow_factory: Callable, blobs: BlobStore, max_bytes: int = MAX_UPLOAD_BYTES) -> None:
        self._uow = uow_factory
        self._blobs = blobs
        self._max = max_bytes

    def upload(self, actor: Actor, doc_id: int, file_name: str, mime: str | None, stream: BinaryIO) -> dict:
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
        if doc["kind"] not in ("file", "paper"):
            raise AppError("document.invalid", {"field": "kind"})
        if doc["status"] not in _REVISABLE:
            raise AppError("document.busy")
        name = sanitize_file_name(file_name)
        try:
            received = self._blobs.receive(stream, self._max)
        except TooLarge:
            raise AppError("upload.too_large") from None
        if received.size == 0:
            self._blobs.discard(received)
            raise AppError("upload.empty")
        with self._uow() as uow:
            same = uow.documents.find_by_hash(received.sha256)
        if same is not None:
            self._blobs.discard(received)
            raise AppError("revision.unchanged" if same["id"] == doc_id else "document.duplicate",
                           {"document_id": same["id"]})
        self._blobs.commit(received)
        with self._uow() as uow:
            doc = self._require(uow, doc_id, for_update=True)
            if doc["status"] not in _REVISABLE:
                raise AppError("document.busy")
            guessed = mimetypes.guess_type(name)[0]
            new_mime = (mime if mime and mime != "application/octet-stream" else guessed) or "application/octet-stream"
            snapshot = {**snapshot_of(doc), "original": original_of(doc)}
            uow.document_versions.add_snapshot(doc_id, snapshot, actor.kind, actor.account_id)
            uow.revisions.set_original(doc_id, received.sha256, name, new_mime, received.size)
            after = self._require(uow, doc_id)
            record(uow, actor, "document.revision_uploaded", after, {
                "from_hash": doc["content_hash"], "to_hash": received.sha256, "original_name": name,
                "size_bytes": received.size})
            uow.jobs.enqueue(KIND_CONVERT, "ingest", {"document_id": doc_id}, document_id=doc_id,
                             requested_by=actor.account_id)
            return detail_view(after)

    def original(self, doc_id: int, commit_id: str) -> tuple[str, str]:
        """(파일 경로, 내려받을 이름). 그 변경 시점의 원본이다."""
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
            commit = find_commit(commits_of(uow, [doc])[doc_id], commit_id)
        original = commit["state"]["original"]
        if doc["kind"] not in ("file", "paper") or not original or not self._blobs.exists(original["content_hash"]):
            raise AppError("revision.no_original")
        return self._blobs.path(original["content_hash"]), original.get("original_name") or "download"

    @staticmethod
    def _require(uow, doc_id: int, for_update: bool = False) -> dict:
        doc = uow.documents.get(doc_id, for_update=for_update)
        if doc is None:
            raise AppError("document.not_found")
        return doc
