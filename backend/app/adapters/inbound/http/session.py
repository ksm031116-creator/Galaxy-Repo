"""GET /api/session (API 약속 "계정"). 1단계는 로그인 없이 소유자 한 명이 쓰는 모드다(설계 §10.1).

화면은 이 응답으로 첫 화면·소유자 전용 메뉴를 정한다. 2단계 계정 기능이 붙으면 이 모듈을 그쪽 것으로 바꾼다.
"""
from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool


def build_router(container) -> APIRouter:
    router = APIRouter()

    @router.get("/api/session")
    async def session():
        actor = await run_in_threadpool(container.get("current_actor"))
        user = None
        if actor.account_id is not None:
            user = {"id": actor.account_id, "login_id": actor.login_id, "role": "owner"}
        return {"mode": "single_owner", "setup_required": False, "user": user}

    return router
