"""30일 지난 휴지통 비우기 (설계 §5.4-3). 변경 로그는 제목을 글자로 남기고 지우지 않는다."""
import logging
from collections.abc import Callable

from app.application.audit.writer import SYSTEM_ACTOR, record
from app.application.ports.ingest import BlobStore
from app.application.ports.objects import KIND_GC_OBJECTS

log = logging.getLogger("ingest")


class PurgeService:
    def __init__(self, uow_factory: Callable, blobs: BlobStore) -> None:
        self._uow = uow_factory
        self._blobs = blobs

    def purge_due(self) -> int:
        with self._uow() as uow:
            due = uow.documents.due_for_purge()
        purged = 0
        for doc in due:
            with self._uow() as uow:
                uow.documents.delete_permanently(doc["id"])
                record(uow, SYSTEM_ACTOR, "document.purged", doc, {"original_name": doc["original_name"]})
            if doc["content_hash"]:
                try:
                    self._blobs.delete(doc["content_hash"])
                except OSError:
                    log.exception("could not delete original %s", doc["content_hash"])
            purged += 1
        if purged:
            with self._uow() as uow:
                uow.jobs.enqueue(KIND_GC_OBJECTS, "ingest", {})  # 안 쓰는 객체 정리(FR108)
        return purged
