"""HTTP 어댑터: 상태 확인, 요청 검사 연결, 화면 내주기, 라우터 등록부."""
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.adapters.inbound.http import health
from app.adapters.inbound.http.app import create_app
from app.bootstrap.container import Container
from app.bootstrap.settings import load_settings

HOST = {"host": "127.0.0.1:8000"}
OK_POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}


class FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *_):
        return None


def make_client(tmp_path, db_up=True, router_modules=None, with_frontend=True):
    env = {}
    if with_frontend:
        (tmp_path / "assets").mkdir()
        (tmp_path / "index.html").write_text("<html>INDEX</html>")
        (tmp_path / "assets" / "a.js").write_text("console.log(1)")
        env["FRONTEND_DIST"] = str(tmp_path)

    def connect():
        if not db_up:
            raise OSError("down")
        return FakeConn()

    container = Container(load_settings(env), connect=connect)
    return TestClient(create_app(container, [health] if router_modules is None else router_modules), base_url="http://127.0.0.1:8000")


def test_health_ok(tmp_path):
    r = make_client(tmp_path).get("/api/health", headers=HOST)
    assert r.status_code == 200 and r.json() == {"status": "ok", "database": "up"}


def test_health_degraded_when_database_down(tmp_path):
    r = make_client(tmp_path, db_up=False).get("/api/health", headers=HOST)
    assert r.status_code == 503 and r.json()["database"] == "down"


def test_unexpected_host_is_403_with_code(tmp_path):
    r = make_client(tmp_path).get("/api/health", headers={"host": "evil.example"})
    assert r.status_code == 403 and r.json() == {"error": {"code": "request.bad_host", "detail": {}}}


def test_frontend_is_served_from_same_origin(tmp_path):
    c = make_client(tmp_path)
    assert "INDEX" in c.get("/", headers=HOST).text
    assert "INDEX" in c.get("/some/page", headers=HOST).text  # 화면 안의 길 안내
    assert c.get("/assets/a.js", headers=HOST).text == "console.log(1)"


def test_frontend_path_traversal_falls_back_to_index(tmp_path):
    (tmp_path.parent / "secret.txt").write_text("SECRET")
    r = make_client(tmp_path).get("/..%2Fsecret.txt", headers=HOST)
    assert r.status_code == 200 and r.text == "<html>INDEX</html>"


def test_unknown_api_path_is_json_404_not_the_page(tmp_path):
    r = make_client(tmp_path).get("/api/nope", headers=HOST)
    assert r.status_code == 404 and r.json() == {"error": {"code": "request.not_found", "detail": {}}}


def test_runs_without_a_built_frontend(tmp_path):
    c = make_client(tmp_path, with_frontend=False)
    assert c.get("/api/health", headers=HOST).status_code == 200


def _post_router():
    r = APIRouter()

    @r.post("/api/ping")
    def ping():
        return {"pong": True}

    class M:
        @staticmethod
        def build_router(container):
            return r

    return M


def test_registry_modules_are_mounted_and_post_is_guarded(tmp_path):
    c = make_client(tmp_path, router_modules=[_post_router()])
    assert c.post("/api/ping", headers=OK_POST).json() == {"pong": True}
    no_header = {k: v for k, v in OK_POST.items() if k != "x-requested-with"}
    r = c.post("/api/ping", headers=no_header)
    assert r.status_code == 403 and r.json()["error"]["code"] == "request.missing_header"
    r = c.post("/api/ping", headers={**OK_POST, "origin": "http://evil.example"})
    assert r.json()["error"]["code"] == "request.bad_origin"


# --- 오류 모양 통일, /api, HEAD, NUL 바이트 (두 작업 줄 합치기 뒤) ---

ERR = lambda code: {"error": {"code": code, "detail": {}}}  # noqa: E731


def test_bare_api_path_is_contract_404(tmp_path):
    c = make_client(tmp_path)
    for path in ("/api", "/api/"):
        r = c.get(path, headers=HOST)
        assert r.status_code == 404 and r.json() == ERR("request.not_found"), path


def test_head_behaves_like_get_without_a_body(tmp_path):
    c = make_client(tmp_path)
    r = c.head("/api/health", headers=HOST)
    assert r.status_code == 200 and r.content == b""
    assert c.head("/api/nope", headers=HOST).status_code == 404
    page = c.head("/", headers=HOST)
    assert page.status_code == 200 and page.content == b""


def test_wrong_method_on_a_known_path_is_a_contract_error(tmp_path):
    # /api 아래의 모르는 조합은 전부 같은 404 모양이다(405가 오더라도 같은 오류 모양)
    r = make_client(tmp_path).delete("/api/health", headers={**OK_POST})
    assert r.status_code in (404, 405) and set(r.json()["error"]) == {"code", "detail"}


def test_validation_errors_use_the_contract_shape(tmp_path):
    from fastapi import APIRouter

    router = APIRouter()

    @router.get("/api/typed/{n}")
    def typed(n: int):
        return {"n": n}

    class M:
        @staticmethod
        def build_router(container):
            return router

    r = make_client(tmp_path, router_modules=[M]).get("/api/typed/abc", headers=HOST)
    assert r.status_code == 400 and r.json() == ERR("request.invalid")


def test_nul_byte_in_path_does_not_crash(tmp_path):
    c = make_client(tmp_path)
    r = c.get("/%00", headers=HOST)
    assert r.status_code == 200 and r.text == "<html>INDEX</html>"
    r = c.get("/assets/%00", headers=HOST)
    assert r.status_code in (200, 404)
    r = make_client(tmp_path, with_frontend=False).get("/%00", headers=HOST)
    assert r.status_code == 404
