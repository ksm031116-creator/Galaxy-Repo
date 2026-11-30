"""논문 주소 넣기 (API_CONTRACT "논문 URL → PDF")와 백업 (FR73, 소유자 전용)."""
from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from app.adapters.inbound.http.common import AppRoute
from app.application.backup.service import is_owner


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AppRoute)
    papers = container.get("paper_intake")
    backups = container.get("backup_service")
    actor_of = container.get("current_actor")

    def forbidden() -> JSONResponse:
        return JSONResponse({"error": {"code": "auth.forbidden", "detail": {}}}, status_code=403)

    @router.post("/api/papers", status_code=201)
    def add_paper(body: dict = Body(...)):
        return {"document": papers.add(actor_of(), str(body.get("url") or ""))}

    @router.get("/api/admin/backups")
    def list_backups():
        if not is_owner(actor_of()):
            return forbidden()
        return backups.list()

    @router.post("/api/admin/backups", status_code=202)
    def create_backup():
        actor = actor_of()
        if not is_owner(actor):
            return forbidden()
        return {"job_id": backups.request(actor)}

    return router
