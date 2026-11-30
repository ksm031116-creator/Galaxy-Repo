"""GET /api/health — 켜져 있는지와 데이터베이스 연결을 알려 준다."""
from fastapi import APIRouter
from fastapi.responses import JSONResponse


def build_router(container) -> APIRouter:
    router = APIRouter()

    @router.get("/api/health")
    def health():
        db_up = container.database_is_up()
        body = {"status": "ok" if db_up else "degraded", "database": "up" if db_up else "down"}
        return JSONResponse(body, status_code=200 if db_up else 503)

    return router
