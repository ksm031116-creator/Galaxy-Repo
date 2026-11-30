"""토큰 한도와 사용량 API (API_CONTRACT "토큰 한도와 사용량"): GET /api/usage, GET·PATCH /api/admin/settings."""
from fastapi import APIRouter, Body

from app.adapters.inbound.http.auth_gate import AccountRoute


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AccountRoute)
    service = container.get("quota.service")
    actor_of = container.get("current_actor")

    @router.get("/api/usage")
    def usage():
        return service.usage_report(actor_of())

    @router.get("/api/admin/settings")
    def get_settings():
        return service.get_settings(actor_of())

    @router.patch("/api/admin/settings")
    def patch_settings(body: dict = Body(...)):
        return service.patch_settings(actor_of(), body)

    return router
