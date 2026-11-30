"""버전 API (API_CONTRACT "버전과 AI 작업 되돌리기")와 관련 자료 API (FR33)."""
from fastapi import APIRouter, Response

from app.adapters.inbound.http.common import AppRoute


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AppRoute)
    versions = container.get("version_service")
    related = container.get("related_service")
    change_sets = container.get("change_set_service")
    actor_of = container.get("current_actor")

    @router.get("/api/documents/{doc_id}/versions")
    def list_versions(doc_id: int):
        return versions.list(doc_id)

    @router.get("/api/documents/{doc_id}/versions/{version_no}")
    def get_version(doc_id: int, version_no: int):
        return versions.get(doc_id, version_no)

    @router.post("/api/documents/{doc_id}/versions/{version_no}/restore")
    def restore_version(doc_id: int, version_no: int):
        return versions.restore(actor_of(), doc_id, version_no)

    @router.get("/api/documents/{doc_id}/related")
    def related_documents(doc_id: int, limit: int | None = None):
        return related.related(doc_id, limit)

    @router.get("/api/change-sets")
    def list_change_sets(limit: int | None = None, cursor: str | None = None):
        return change_sets.list(limit, cursor)

    @router.post("/api/change-sets/{set_id}/revert", status_code=204)
    def revert_change_set(set_id: int):
        change_sets.revert(actor_of(), set_id)
        return Response(status_code=204)

    return router
