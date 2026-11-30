"""`accounts` 모드의 요청 문지기와 계정·휴지통·로그 라우터가 함께 쓰는 도구.

- 문지기: /api 요청에 로그인 상태가 없으면 401 auth.required (health, session, setup, auth/* 는 예외).
- 로그인한 계정은 ContextVar 로 `current_actor` 에 전달한다.
- AccountRoute: AppError 를 계약의 오류 모양으로 바꾼다(계정 쪽 코드의 상태 번호 포함).
"""
from collections.abc import Callable
from contextvars import ContextVar

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

from app.adapters.inbound.http.common import status_for
from app.application.accounts.service import AccountService
from app.application.audit.writer import Actor
from app.application.errors import AppError
from app.domain.accounts import SESSION_TTL

COOKIE_NAME = "ga_session"
ACTOR_CONTEXT: ContextVar[Actor | None] = ContextVar("ga_request_actor", default=None)
PUBLIC_PATHS = frozenset({"/api/health", "/api/session", "/api/setup"})
PUBLIC_PREFIXES = ("/api/auth/",)

_STATUS = {
    "auth.required": 401, "auth.bad_credentials": 401, "auth.pending": 401, "auth.rejected": 401,
    "auth.locked": 401, "auth.forbidden": 403, "auth.id_taken": 409, "auth.too_many_requests": 429,
    "account.invalid_state": 409, "auth.mode_disabled": 404,
}


def account_status_for(code: str) -> int:
    return _STATUS.get(code) or status_for(code)


def error_json(exc: AppError) -> JSONResponse:
    return JSONResponse({"error": {"code": exc.code, "detail": exc.detail}}, status_code=account_status_for(exc.code))


class AccountRoute(APIRoute):
    def get_route_handler(self) -> Callable:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                return await original(request)
            except AppError as exc:
                return error_json(exc)

        return handler


def is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


def is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(COOKIE_NAME, token, max_age=int(SESSION_TTL.total_seconds()), path="/", httponly=True,
                        samesite="lax", secure=is_https(request))


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")


def make_auth_gate(service: AccountService, context: ContextVar = ACTOR_CONTEXT):
    async def gate(request: Request, call_next):
        path = request.url.path
        if path != "/api" and not path.startswith("/api/"):
            return await call_next(request)  # 화면 파일은 로그인 없이 받는다(자료는 하나도 들어 있지 않다)
        token = request.cookies.get(COOKIE_NAME)
        actor = await run_in_threadpool(service.resolve_session, token) if token else None
        if actor is None and not is_public(path):
            return error_json(AppError("auth.required"))
        ctx = context.set(actor)
        try:
            response = await call_next(request)
        finally:
            context.reset(ctx)
        if actor is not None and path != "/api/auth/logout" and token:
            set_session_cookie(response, request, token)  # 쓸 때마다 브라우저 쿠키 수명도 민다
        return response

    return gate
