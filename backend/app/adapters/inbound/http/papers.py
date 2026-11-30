"""논문 주소 넣기 (API_CONTRACT "논문 URL → PDF")와 백업 (FR73, 소유자 전용)."""
from fastapi import APIRouter, Body

from app.adapters.inbound.http.auth_gate import AccountRoute
from app.application.backup.service import is_owner
from app.application.errors import AppError


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AccountRoute)
    papers = container.get("paper_intake")
    backups = container.get("backup_service")
    actor_of = container.get("current_actor")

    def require_owner(actor) -> None:
        if not is_owner(actor):
            raise AppError("auth.forbidden")

    @router.post("/api/papers", status_code=201)
    def add_paper(body: dict = Body(...)):
        return {"document": papers.add(actor_of(), str(body.get("url") or ""))}

    @router.get("/api/admin/backups")
    def list_backups():
        require_owner(actor_of())
        return backups.list()

    @router.post("/api/admin/backups", status_code=202)
    def create_backup():
        actor = actor_of()
        require_owner(actor)
        return {"job_id": backups.request(actor)}

    return router
