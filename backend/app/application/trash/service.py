"""휴지통: 목록, 복구, 완전 삭제 (FR70, 설계 §5.4).

저장소 모양:
uow.trash: list_trashed(), get_trashed(id, for_update), restore(id, category_id), uncategorized_id()
uow.category_tree: graph() -> {id: {parent_id, deleted, merged_into_id}}, descendants(id) -> [id, ...]
uow.documents.delete_permanently(id)
"""
import logging
from collections.abc import Callable

from app.application.audit.writer import Actor, record
from app.application.documents.views import detail_view, iso, summary_view
from app.application.errors import AppError
from app.application.ports.ingest import BlobStore
from app.application.ports.jobs import KIND_REINDEX
from app.application.ports.objects import KIND_GC_OBJECTS
from app.domain import permissions
from app.domain.trash import purge_at, resolve_restore_category

log = logging.getLogger("trash")


def _require(actor: Actor, action: str) -> None:
    if not permissions.can(actor.role, action):
        raise AppError("auth.forbidden")


class TrashService:
    def __init__(self, uow_factory: Callable, blobs: BlobStore) -> None:
        self._uow = uow_factory
        self._blobs = blobs

    def list(self, actor: Actor) -> dict:
        _require(actor, "trash.read")
        with self._uow() as uow:
            rows = uow.trash.list_trashed()
        return {"items": [{**summary_view(r), "purge_at": iso(purge_at(r["deleted_at"]))} for r in rows]}

    def restore(self, actor: Actor, doc_id: int) -> dict:
        _require(actor, "documents.restore")
        with self._uow() as uow:
            doc = uow.trash.get_trashed(doc_id, for_update=True)
            if doc is None:
                raise AppError("document.not_found")
            outcome = resolve_restore_category(doc["category_id"], uow.category_tree.graph(),
                                               uow.trash.uncategorized_id())
            uow.trash.restore(doc_id, outcome.category_id)
            note = {"category_changed": outcome.changed, "reason": outcome.reason,
                    "original_category_id": doc["category_id"] if outcome.changed else None}
            after = uow.documents.get(doc_id)
            record(uow, actor, "document.restored", after, note)
            uow.jobs.enqueue(KIND_REINDEX, "ingest", {"document_id": doc_id, "scope": "all"},
                             document_id=doc_id, requested_by=actor.account_id)
            return {**detail_view(after), "restore_detail": note}

    def purge(self, actor: Actor, doc_id: int) -> None:
        _require(actor, "documents.purge")
        with self._uow() as uow:
            doc = uow.trash.get_trashed(doc_id, for_update=True)
            if doc is None:
                raise AppError("document.not_found")
            uow.documents.delete_permanently(doc_id)
            record(uow, actor, "document.purged", doc, {"original_name": doc["original_name"]})
            uow.jobs.enqueue(KIND_GC_OBJECTS, "ingest", {})  # 안 쓰는 객체 정리(FR108)
        if doc["content_hash"]:
            try:
                self._blobs.delete(doc["content_hash"])
            except OSError:
                log.exception("could not delete original %s", doc["content_hash"])
