"""변경 로그 API (API_CONTRACT "변경 로그와 휴지통"). 읽기만 있다. 고치거나 지우는 주소는 없다(FR62)."""
from fastapi import APIRouter

from app.adapters.inbound.http.auth_gate import AccountRoute


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AccountRoute)
    queries = container.get("audit_queries")
    actor_of = container.get("current_actor")

    @router.get("/api/audit")
    def list_audit(actor: str | None = None, login_id: str | None = None, action: str | None = None,
                   document_id: int | None = None, limit: int | None = None, cursor: str | None = None):
        return queries.list(actor_of(), actor, login_id, action, document_id, limit, cursor)

    return router
