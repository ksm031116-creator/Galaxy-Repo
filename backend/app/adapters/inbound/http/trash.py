"""휴지통 API (API_CONTRACT "변경 로그와 휴지통")."""
from fastapi import APIRouter, Response

from app.adapters.inbound.http.auth_gate import AccountRoute


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AccountRoute)
    service = container.get("trash_service")
    actor_of = container.get("current_actor")

    @router.get("/api/trash")
    def list_trash():
        return service.list(actor_of())

    @router.post("/api/trash/{doc_id}/restore")
    def restore(doc_id: int):
        return service.restore(actor_of(), doc_id)

    @router.delete("/api/trash/{doc_id}", status_code=204)
    def purge(doc_id: int):
        service.purge(actor_of(), doc_id)
        return Response(status_code=204)

    return router
