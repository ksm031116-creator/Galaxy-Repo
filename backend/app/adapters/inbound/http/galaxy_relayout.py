"""POST /api/galaxy/relayout — 다시 배치 작업을 넣고 202 {job_id} (API 약속 "전체 구조 화면")."""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool


def build_router(container) -> APIRouter:
    router = APIRouter()

    @router.post("/api/galaxy/relayout")
    async def relayout():
        job_id = await run_in_threadpool(container.get("galaxy.request_relayout").run)
        return JSONResponse({"job_id": job_id}, status_code=202)

    return router
