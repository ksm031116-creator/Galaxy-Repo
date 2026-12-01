"""Yggdrasil Diff 주소: accounts 모드에서 로그인 없으면 401, 오류 코드의 상태 번호, 응답 그대로 내주기."""
import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.http import yggdrasil
from app.adapters.inbound.http.app import create_app
from app.application.audit.writer import Actor
from app.application.errors import AppError
from app.bootstrap.container import Container
from app.bootstrap.features import accounts as accounts_feature
from app.bootstrap.settings import load_settings
from tests.unit.accounts_fakes import AccStore, AccountsUow, FakeClock, FakeCodes, FakeHasher, FakeTokens
from tests.unit.adapters.test_accounts_http import BASE, POST, FakeConn
from tests.unit.fakes import FakeBlobs


class Queries:
    def tree(self, limit_per_document=None, max_documents=None, category_id=None, direct_category_ids=None,
             max_per_category=None):
        if category_id == 404:
            raise AppError("category.not_found")
        out = {"tree": [limit_per_document, max_documents], "category_id": category_id}
        if direct_category_ids is not None or max_per_category is not None:
            out["direct"] = [direct_category_ids, max_per_category]
        return out

    def log(self, document_id=None, category_id=None, actor=None, limit=None, cursor=None):
        if cursor == "bad":
            raise AppError("cursor.invalid")
        return {"items": [], "next_cursor": None, "args": [document_id, category_id, actor, limit]}

    def diff(self, document_id, to, from_=None):
        if to == "nope":
            raise AppError("commit.not_found")
        return {"document_id": document_id, "to": to, "from": from_}

    def storage(self):
        return {"objects": 0}

    def overview(self):
        return {"generated_at": "2026-12-01T00:00:00Z", "categories": []}


class Revisions:
    def __init__(self, tmp):
        self.tmp = tmp

    def upload(self, actor, doc_id, name, mime, stream, authored_at=None, note=None, analyze=None):
        data = stream.read()
        if data == b"same":
            raise AppError("revision.unchanged")
        if data == b"dup":
            raise AppError("document.duplicate")
        if data == b"big":
            raise AppError("upload.too_large")
        return {"id": doc_id, "name": name}

    def original(self, doc_id, commit_id):
        if commit_id == "nofile":
            raise AppError("revision.no_original")
        path = self.tmp / "f.bin"
        path.write_bytes(b"orig")
        return str(path), "한글 이름.py"


def make_client(tmp_path, mode):
    c = Container(load_settings({}), connect=lambda: FakeConn())
    c.provide("blob_store", FakeBlobs())
    c.provide("current_actor", lambda: Actor(kind="user", account_id=1, login_id="owner"))
    c.provide("yggdrasil_queries", Queries())
    c.provide("revision_service", Revisions(tmp_path))
    if mode == "accounts":
        store = AccStore("setup_pending")
        c.uow = lambda: AccountsUow(store)  # noqa: E731
        accounts_feature.wire(c, environ={"GA_AUTH_MODE": "accounts"}, hasher=FakeHasher(), tokens=FakeTokens(),
                              clock=FakeClock(), code_source=FakeCodes("ABCDEFGHJKMNPQRS"))
    return TestClient(create_app(c, [yggdrasil]), base_url="http://127.0.0.1:8000")


@pytest.mark.parametrize("method,path", [
    ("get", "/api/yggdrasil/tree"), ("get", "/api/yggdrasil/log"), ("get", "/api/yggdrasil/diff?document_id=1&to=abc"),
    ("get", "/api/yggdrasil/storage"), ("get", "/api/yggdrasil/overview"), ("post", "/api/documents/1/revisions"),
    ("get", "/api/documents/1/revisions/abc1234/original")])
def test_unauthenticated_requests_get_401_in_accounts_mode(tmp_path, method, path):
    r = make_client(tmp_path, "accounts").request(method, path, headers=POST)
    assert r.status_code == 401 and r.json()["error"]["code"] == "auth.required"


def test_reads_pass_arguments_through(tmp_path):
    c = make_client(tmp_path, "single_owner")
    assert c.get("/api/yggdrasil/tree?limit_per_document=5&max_documents=9", headers=BASE).json() == {
        "tree": [5, 9], "category_id": None}
    assert c.get("/api/yggdrasil/tree?category_id=4", headers=BASE).json()["category_id"] == 4
    assert c.get("/api/yggdrasil/tree?category_id=404", headers=BASE).status_code == 404
    assert c.get("/api/yggdrasil/log?document_id=3&category_id=2&actor=ai&limit=7", headers=BASE).json()["args"] == [3, 2, "ai", 7]
    assert c.get("/api/yggdrasil/diff?document_id=3&to=aaa&from=bbb", headers=BASE).json() == {
        "document_id": 3, "to": "aaa", "from": "bbb"}
    assert c.get("/api/yggdrasil/diff?document_id=3&to=aaa", headers=BASE).json()["from"] is None
    assert c.get("/api/yggdrasil/storage", headers=BASE).json() == {"objects": 0}
    assert c.get("/api/yggdrasil/overview", headers=BASE).json() == {"generated_at": "2026-12-01T00:00:00Z",
                                                                     "categories": []}


def test_tree_direct_category_ids_are_split_from_a_comma_string(tmp_path):
    c = make_client(tmp_path, "single_owner")
    r = c.get("/api/yggdrasil/tree?direct_category_ids=12,15,18&max_per_category=7&limit_per_document=3", headers=BASE)
    assert r.json()["direct"] == [[12, 15, 18], 7] and r.json()["tree"] == [3, None]
    assert c.get("/api/yggdrasil/tree?direct_category_ids=%2012%20,15", headers=BASE).json()["direct"] == [[12, 15], None]
    assert c.get("/api/yggdrasil/tree?direct_category_ids=4", headers=BASE).json()["direct"] == [[4], None]
    dup = ",".join(["3"] * 60 + [str(i) for i in range(1, 50)])  # 중복을 빼면 49개
    assert c.get(f"/api/yggdrasil/tree?direct_category_ids={dup}", headers=BASE).status_code == 200
    fifty = ",".join(str(i) for i in range(1, 51))
    assert c.get(f"/api/yggdrasil/tree?direct_category_ids={fifty}", headers=BASE).json()["direct"][0] == list(range(1, 51))
    assert "direct" not in c.get("/api/yggdrasil/tree?direct_category_ids=", headers=BASE).json()  # 빈 값은 안 준 것
    assert "direct" not in c.get("/api/yggdrasil/tree", headers=BASE).json()


@pytest.mark.parametrize("value", ["abc", "12,x", "12,,15", "1.5", "-3", "12;15", ",".join(str(i) for i in range(1, 52))])
def test_tree_bad_direct_category_ids_are_400(tmp_path, value):
    c = make_client(tmp_path, "single_owner")
    r = c.get("/api/yggdrasil/tree", params={"direct_category_ids": value}, headers=BASE)
    assert r.status_code == 400 and r.json()["error"]["code"] == "request.invalid"


def test_error_codes_map_to_status_numbers(tmp_path):
    c = make_client(tmp_path, "single_owner")
    assert c.get("/api/yggdrasil/diff?document_id=3&to=nope", headers=BASE).status_code == 404
    assert c.get("/api/yggdrasil/log?cursor=bad", headers=BASE).status_code == 400
    assert c.get("/api/yggdrasil/diff?to=x", headers=BASE).status_code == 400  # document_id 없음
    for data, status, code in ((b"same", 409, "revision.unchanged"), (b"dup", 409, "document.duplicate"),
                               (b"big", 413, "upload.too_large")):
        r = c.post("/api/documents/1/revisions", headers=POST, files={"file": ("a.py", data)})
        assert (r.status_code, r.json()["error"]["code"]) == (status, code)
    assert c.post("/api/documents/1/revisions", headers=POST).status_code == 400
    ok = c.post("/api/documents/1/revisions", headers=POST, files={"file": ("a.py", b"new")})
    assert ok.status_code == 200 and ok.json() == {"id": 1, "name": "a.py"}


def test_original_download_uses_the_same_safe_headers(tmp_path):
    c = make_client(tmp_path, "single_owner")
    r = c.get("/api/documents/1/revisions/abc1234/original", headers=BASE)
    assert r.status_code == 200 and r.content == b"orig"
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-security-policy"] == "sandbox"
    assert "attachment" in r.headers["content-disposition"] and "UTF-8''" in r.headers["content-disposition"]
    missing = c.get("/api/documents/1/revisions/nofile/original", headers=BASE)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "revision.no_original"
