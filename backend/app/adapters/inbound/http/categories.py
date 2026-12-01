"""카테고리 지우기 API (API_CONTRACT "카테고리"). 목록 읽기는 reads.py 에 있다."""
from fastapi import APIRouter, Response

from app.adapters.inbound.http.auth_gate import AccountRoute


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AccountRoute)
    service = container.get("category_delete_service")
    actor_of = container.get("current_actor")

    @router.delete("/api/categories/{category_id}", status_code=204)
    def delete_category(category_id: int):
        service.delete(actor_of(), category_id)
        return Response(status_code=204)

    return router
