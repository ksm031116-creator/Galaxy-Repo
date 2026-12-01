"""라우터 공통: 응용 오류(AppError)를 API_CONTRACT 의 오류 모양으로 바꾼다."""
from collections.abc import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.application.errors import AppError

_STATUS = {
    "upload.too_large": 413,
    "document.conflict": 409, "document.duplicate": 409, "document.in_trash": 409, "document.busy": 409,
    "category.not_empty": 409, "category.protected": 409,
    "change_set.already_reverted": 409, "revision.unchanged": 409, "revision.no_original": 404, "ai.quota_exceeded": 429, "ai.member_disabled": 403,
}


def status_for(code: str) -> int:
    if code in _STATUS:
        return _STATUS[code]
    if code.endswith(".not_found"):
        return 404
    return 400


def error_response(exc: AppError) -> JSONResponse:
    return JSONResponse({"error": {"code": exc.code, "detail": exc.detail}}, status_code=status_for(exc.code))


class AppRoute(APIRoute):
    def get_route_handler(self) -> Callable:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                return await original(request)
            except AppError as exc:
                return error_response(exc)

        return handler
