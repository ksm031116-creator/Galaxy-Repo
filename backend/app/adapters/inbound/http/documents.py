"""자료 API (API_CONTRACT "자료")."""
from urllib.parse import quote

from fastapi import APIRouter, Body, File, Form, Response, UploadFile
from fastapi.responses import FileResponse

from app.adapters.inbound.http.common import AppRoute
from app.application.errors import AppError


def content_disposition(name: str) -> str:
    ascii_name = "".join(c if 32 < ord(c) < 127 and c not in '"\\;' else "_" for c in name) or "download"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}"


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AppRoute)
    intake = container.get("intake_service")
    docs = container.get("document_service")
    actor_of = container.get("current_actor")

    @router.post("/api/documents/files")
    def upload_files(files: list[UploadFile] = File(...), authored_at: str | None = Form(None),
                     note: str | None = Form(None), analyze: str | None = Form(None),
                     category_root: str | None = Form(None), title: str | None = Form(None)):
        items = intake.upload_files(actor_of(), [(f.filename or "file", f.content_type, f.file) for f in files],
                                    authored_at, note, analyze, category_root, title)
        return {"items": items}

    @router.post("/api/documents/url", status_code=201)
    def add_url(body: dict = Body(...)):
        return {"document": intake.add_url(actor_of(), str(body.get("url") or ""))}

    @router.post("/api/documents/memo", status_code=201)
    def add_memo(body: dict = Body(...)):
        return {"document": intake.add_memo(actor_of(), body.get("title"), str(body.get("text") or ""))}

    @router.get("/api/documents")
    def list_documents(category_id: int | None = None, status: str | None = None, kind: str | None = None,
                       limit: int | None = None, cursor: str | None = None,
                       include_descendants: bool = False):
        return docs.list(category_id, status, kind, limit, cursor, include_descendants)

    @router.get("/api/documents/{doc_id}")
    def get_document(doc_id: int):
        return docs.get(doc_id)

    @router.patch("/api/documents/{doc_id}")
    def patch_document(doc_id: int, body: dict = Body(...)):
        return docs.patch(actor_of(), doc_id, body)

    @router.delete("/api/documents/{doc_id}", status_code=204)
    def delete_document(doc_id: int):
        docs.delete(actor_of(), doc_id)
        return Response(status_code=204)

    @router.post("/api/documents/{doc_id}/reanalyze", status_code=202)
    def reanalyze(doc_id: int):
        return {"job_id": docs.reanalyze(actor_of(), doc_id)}

    @router.post("/api/documents/{doc_id}/retry", status_code=202)
    def retry(doc_id: int):
        return {"job_id": docs.retry(actor_of(), doc_id)}

    @router.get("/api/documents/{doc_id}/original")
    def original(doc_id: int):
        path, name = docs.original(doc_id)
        try:
            return FileResponse(path, media_type="application/octet-stream", headers={
                "Content-Disposition": content_disposition(name),
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox",
            })
        except FileNotFoundError:
            raise AppError("document.not_found") from None

    return router
