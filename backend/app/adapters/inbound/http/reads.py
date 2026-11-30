"""읽기 전용 API: 카테고리 목록, 전체 구조 화면 자료, 상태."""
from fastapi import APIRouter


def build_router(container) -> APIRouter:
    router = APIRouter()
    categories = container.get("category_queries")
    galaxy = container.get("galaxy_queries")
    status = container.get("status_queries")
    actor_of = container.get("current_actor")

    @router.get("/api/categories")
    def list_categories():
        return categories.list()

    @router.get("/api/galaxy")
    def get_galaxy():
        return galaxy.get()

    @router.get("/api/status")
    def get_status():
        return status.get(actor_of())

    return router
