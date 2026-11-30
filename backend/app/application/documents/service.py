"""자료 보기·고치기·삭제·다시 시도·다시 정리·원본 (설계 §5.4, §5.5)."""
import base64
from collections.abc import Callable

from app.application.audit.writer import Actor, record
from app.application.documents.views import detail_view, summary_view
from app.application.errors import AppError
from app.application.ports.ingest import BlobStore
from app.application.ports.papers import KIND_PAPER_FETCH
from app.application.ports.jobs import KIND_ANALYZE, KIND_CONVERT, KIND_FETCH, KIND_REINDEX
from app.domain.document_status import DocumentStatus as S
from app.domain.versions import snapshot_of

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
TRASH_DAYS = 30
_EDITABLE = ("title", "summary", "keywords", "category_id", "body_markdown", "locks")
_LOCK_FIELDS = {"title": "title_locked", "summary": "summary_locked", "category_id": "category_locked"}
_REANALYZE_OK = {S.DONE.value, S.AI_FAILED.value, S.CONVERT_FAILED.value, S.WAITING_AI.value, S.ANALYZING.value}


def encode_cursor(doc_id: int) -> str:
    return base64.urlsafe_b64encode(f"id:{doc_id}".encode()).decode()


def decode_cursor(cursor: str | None) -> int | None:
    if not cursor:
        return None
    try:
        return int(base64.urlsafe_b64decode(cursor.encode()).decode().removeprefix("id:"))
    except Exception:
        raise AppError("cursor.invalid") from None


class DocumentService:
    def __init__(self, uow_factory: Callable, blobs: BlobStore) -> None:
        self._uow = uow_factory
        self._blobs = blobs

    def list(self, category_id=None, status=None, kind=None, limit: int | None = None, cursor: str | None = None,
             include_descendants: bool = False) -> dict:
        limit = min(max(limit or DEFAULT_LIMIT, 1), MAX_LIMIT)
        after = decode_cursor(cursor)
        with self._uow() as uow:
            if include_descendants and category_id is not None:
                category_id = uow.category_tree.descendants(category_id)  # 자기 자신과 아래 카테고리 전부
            rows = uow.documents.list(category_id=category_id, status=status, kind=kind, limit=limit + 1, after_id=after)
            total = uow.documents.count(category_id=category_id, status=status, kind=kind)
        page = rows[:limit]
        nxt = encode_cursor(page[-1]["id"]) if len(rows) > limit else None
        return {"items": [summary_view(r) for r in page], "next_cursor": nxt, "total": total}

    def get(self, doc_id: int) -> dict:
        with self._uow() as uow:
            return detail_view(self._require(uow, doc_id))

    def patch(self, actor: Actor, doc_id: int, body: dict) -> dict:
        version = body.get("row_version")
        if not isinstance(version, int):
            raise AppError("document.invalid", {"field": "row_version"})
        with self._uow() as uow:
            doc = self._require(uow, doc_id, for_update=True)
            if doc["row_version"] != version:
                raise AppError("document.conflict", {"current": detail_view(doc)})
            fields, changed = self._plan(uow, doc, body)
            if not changed and "locks" not in body:
                return detail_view(doc)
            uow.document_versions.add_snapshot(doc_id, snapshot_of(doc), "user", actor.account_id)
            if "body_markdown" in body:
                uow.document_texts.upsert(doc_id, body["body_markdown"], doc.get("converter"), doc.get("quality_note"))
            uow.documents.update(doc_id, fields, bump_version=True)
            after = self._require(uow, doc_id)
            record(uow, actor, "document.updated", after, {"fields": sorted(changed)})
            scope = "all" if "body_markdown" in changed else "meta" if changed & {"title", "summary", "keywords"} else None
            if scope:
                uow.jobs.enqueue(KIND_REINDEX, "ingest", {"document_id": doc_id, "scope": scope},
                                 document_id=doc_id, requested_by=actor.account_id)
            return detail_view(after)

    def _plan(self, uow, doc: dict, body: dict) -> tuple[dict, set]:
        fields: dict = {}
        changed: set = set()
        for key in ("title", "summary"):
            if key in body and body[key] != doc[key]:
                if not isinstance(body[key], str):
                    raise AppError("document.invalid", {"field": key})
                fields[key] = body[key]
                fields[_LOCK_FIELDS[key]] = True
                changed.add(key)
        if "keywords" in body and list(body["keywords"] or []) != list(doc["keywords"] or []):
            fields["keywords"] = [str(k) for k in body["keywords"]]
            changed.add("keywords")
        if "category_id" in body and body["category_id"] != doc["category_id"]:
            if not uow.categories_read.exists(body["category_id"]):
                raise AppError("category.not_found")
            fields.update(category_id=body["category_id"], category_by="user", category_locked=True)
            changed.add("category_id")
        if "body_markdown" in body and body["body_markdown"] != (doc.get("markdown") or ""):
            changed.add("body_markdown")
        for name, value in (body.get("locks") or {}).items():  # 사람이 직접 정한 잠금이 자동 잠금보다 앞선다
            col = {"title": "title_locked", "summary": "summary_locked", "category": "category_locked"}.get(name)
            if col is None or not isinstance(value, bool):
                raise AppError("document.invalid", {"field": "locks"})
            fields[col] = value
        return fields, changed

    def delete(self, actor: Actor, doc_id: int) -> None:
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
            uow.documents.soft_delete(doc_id, actor.account_id, TRASH_DAYS)
            record(uow, actor, "document.deleted", doc)

    def retry(self, actor: Actor, doc_id: int) -> int:
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
            if doc["status"] not in (S.CONVERT_FAILED.value, S.AI_FAILED.value, S.DONE.value, S.QUEUED.value):
                raise AppError("document.busy")
            uow.documents.update(doc_id, {"status": S.QUEUED.value, "status_detail": None})
            kind = KIND_FETCH if doc["kind"] == "url" else KIND_CONVERT
            lane = "ingest"
            if doc["kind"] == "paper" and not doc["content_hash"]:  # PDF 를 아직 못 받은 논문은 처음부터 다시 찾는다
                kind = KIND_PAPER_FETCH
            payload = {"document_id": doc_id, **({"url": doc["source_url"]} if kind in (KIND_FETCH, KIND_PAPER_FETCH) else {})}
            job_id = uow.jobs.enqueue(kind, lane, payload, document_id=doc_id, requested_by=actor.account_id)
            record(uow, actor, "document.retried", doc)
            return job_id

    def reanalyze(self, actor: Actor, doc_id: int) -> int:
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
            if doc["status"] not in _REANALYZE_OK:
                raise AppError("document.busy")
            failed = doc["status"] == S.CONVERT_FAILED.value
            uow.documents.update(doc_id, {"status": S.ANALYZING.value,
                                          "status_detail": doc["status_detail"] if failed else None})
            payload = {"document_id": doc_id, "reanalyze": True, "convert_failed": failed,
                       "convert_reason": doc["status_detail"] if failed else None}
            uploader = doc.get("uploaded_by")
            detail = None
            if actor.role == "owner" and uploader is not None and uploader != actor.account_id:
                # 소유자가 팀원 자료를 대신 처리한다: 소유자 사용량으로 세고, 기록에 "대신 처리"를 남긴다(AI05)
                payload["on_behalf_of_account_id"] = uploader
                detail = {"on_behalf": True, "uploader": (doc.get("uploader") or {}).get("login_id")}
            job_id = uow.jobs.enqueue(KIND_ANALYZE, "ai", payload, document_id=doc_id, requested_by=actor.account_id)
            record(uow, actor, "document.reanalyze_requested", doc, detail)
            return job_id

    def original(self, doc_id: int) -> tuple[str, str]:
        """(파일 경로, 내려받을 때 쓸 이름)"""
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
        if doc["kind"] not in ("file", "paper") or not doc["content_hash"] or not self._blobs.exists(doc["content_hash"]):
            raise AppError("document.not_found")
        return self._blobs.path(doc["content_hash"]), doc["original_name"] or "download"

    @staticmethod
    def _require(uow, doc_id: int, for_update: bool = False) -> dict:
        doc = uow.documents.get(doc_id, for_update=for_update)
        if doc is None:
            raise AppError("document.not_found")
        return doc
