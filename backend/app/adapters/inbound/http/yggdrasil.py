"""Yggdrasil Diff API (API_CONTRACT "Yggdrasil Diff"): 첫 화면 카테고리 수, 나무, 변경 목록, 차이, 저장 공간, 새 버전 올리기, 시점별 원본."""
from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from app.adapters.inbound.http.auth_gate import AccountRoute
from app.adapters.inbound.http.documents import content_disposition
from app.application.errors import AppError

MAX_DIRECT_CATEGORIES = 50


def _category_ids(value: str | None) -> list[int] | None:
    """`12,15,18` -> [12, 15, 18] (중복은 한 번). 빈 값은 안 준 것. 숫자가 아니거나 50개를 넘으면 400."""
    if value is None or not value.strip():
        return None
    parts = [p.strip() for p in value.split(",")]
    if not all(p.isascii() and p.isdigit() for p in parts):
        raise AppError("request.invalid", {"field": "direct_category_ids"})
    ids = sorted({int(p) for p in parts})
    if len(ids) > MAX_DIRECT_CATEGORIES:
        raise AppError("request.invalid", {"field": "direct_category_ids"})
    return ids


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AccountRoute)
    queries = container.get("yggdrasil_queries")
    revisions = container.get("revision_service")
    actor_of = container.get("current_actor")

    @router.get("/api/yggdrasil/overview")
    def overview():
        return queries.overview()

    @router.get("/api/yggdrasil/tree")
    def tree(limit_per_document: int | None = None, max_documents: int | None = None, category_id: int | None = None,
             direct_category_ids: str | None = None, max_per_category: int | None = None):
        direct = _category_ids(direct_category_ids)
        if direct is None:
            return queries.tree(limit_per_document, max_documents, category_id)
        return queries.tree(limit_per_document, max_documents, category_id, direct, max_per_category)

    @router.get("/api/yggdrasil/log")
    def log(document_id: int | None = None, category_id: int | None = None, actor: str | None = None,
            limit: int | None = None, cursor: str | None = None):
        return queries.log(document_id, category_id, actor, limit, cursor)

    @router.get("/api/yggdrasil/diff")
    def diff(document_id: int, to: str, from_: str | None = Query(None, alias="from")):
        return queries.diff(document_id, to, from_)

    @router.get("/api/yggdrasil/storage")
    def storage():
        return queries.storage()

    @router.post("/api/documents/{doc_id}/revisions")
    def upload_revision(doc_id: int, file: UploadFile = File(...), authored_at: str | None = Form(None),
                        note: str | None = Form(None), analyze: str | None = Form(None)):
        return revisions.upload(actor_of(), doc_id, file.filename or "file", file.content_type, file.file,
                                authored_at, note, analyze)

    @router.get("/api/documents/{doc_id}/revisions/{commit_id}/original")
    def revision_original(doc_id: int, commit_id: str):
        path, name = revisions.original(doc_id, commit_id)
        try:
            return FileResponse(path, media_type="application/octet-stream", headers={
                "Content-Disposition": content_disposition(name),
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox",
            })
        except FileNotFoundError:
            raise AppError("revision.no_original") from None

    return router
