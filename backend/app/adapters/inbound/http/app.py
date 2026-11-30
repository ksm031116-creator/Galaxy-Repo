"""FastAPI 앱 조립. 라우터 등록부, 요청 검사, 빌드된 화면 내주기."""
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.adapters.inbound.http.guard import make_guard_middleware
from app.adapters.inbound.http.registry import ROUTER_MODULES

if TYPE_CHECKING:
    from app.bootstrap.container import Container


def create_app(container: "Container", router_modules: list | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    for gate in container.get_optional("http_middlewares") or []:  # 로그인 문지기. 요청 검사(guard)보다 안쪽에서 돈다
        app.middleware("http")(gate)
    app.middleware("http")(make_guard_middleware(container.settings.guard_policy()))
    for module in ROUTER_MODULES if router_modules is None else router_modules:
        app.include_router(module.build_router(container))

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(path: str):
        return JSONResponse({"code": "request.not_found"}, status_code=404)

    dist = container.settings.frontend_dist
    if dist and (Path(dist) / "index.html").is_file():
        root = Path(dist).resolve()
        if (root / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            candidate = (root / path).resolve()
            if path and candidate.is_file() and root in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(root / "index.html")  # 화면 안의 길 안내용

    return app
