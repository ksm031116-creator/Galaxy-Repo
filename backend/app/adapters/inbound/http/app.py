"""FastAPI 앱 조립. 라우터 등록부, 요청 검사, 빌드된 화면 내주기.

오류는 모두 API 약속의 모양 `{"error": {"code", "detail"}}`이다(요청 검사 403, 없는 /api 주소 404,
허용하지 않는 메서드 405, 입력 형식 오류 400). HEAD는 GET과 같이 처리하고 본문만 뺀다.
"""
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.adapters.inbound.http.guard import make_guard_middleware
from app.adapters.inbound.http.registry import ROUTER_MODULES

if TYPE_CHECKING:
    from app.bootstrap.container import Container

_HTTP_CODES = {404: "request.not_found", 405: "request.method_not_allowed"}


def error_json(status: int, code: str, detail: dict | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "detail": detail or {}}}, status_code=status)


async def _head_as_get(request: Request, call_next):
    """HEAD 요청은 GET으로 돌리고 본문만 버린다(머리글과 상태는 같다)."""
    if request.method != "HEAD":
        return await call_next(request)
    request.scope["method"] = "GET"
    response = await call_next(request)
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(status_code=response.status_code, headers=headers)


def create_app(container: "Container", router_modules: list | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.middleware("http")(_head_as_get)
    for gate in container.get_optional("http_middlewares") or []:  # 로그인 문지기. 요청 검사(guard)보다 안쪽에서 돈다
        app.middleware("http")(gate)
    app.middleware("http")(make_guard_middleware(container.settings.guard_policy()))  # 바깥쪽: 먼저 검사

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error_json(exc.status_code, _HTTP_CODES.get(exc.status_code, "request.error"))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return error_json(400, "request.invalid")

    for module in ROUTER_MODULES if router_modules is None else router_modules:
        app.include_router(module.build_router(container))

    @app.api_route("/api", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(path: str = ""):
        return error_json(404, "request.not_found")

    dist = container.settings.frontend_dist
    if dist and (Path(dist) / "index.html").is_file():
        root = Path(dist).resolve()
        if (root / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            try:
                candidate = (root / path).resolve()
                is_file = bool(path) and candidate.is_file() and root in candidate.parents
            except (ValueError, OSError):  # NUL 바이트 같은 쓸 수 없는 경로
                is_file = False
            if is_file:
                return FileResponse(candidate)
            return FileResponse(root / "index.html")  # 화면 안의 길 안내용

    return app
