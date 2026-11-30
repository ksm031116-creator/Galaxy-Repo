"""두 모드를 FastAPI 앱 전체로 확인한다(메모리 가짜 저장소). 계약의 모양, 상태 번호, 쿠키, 문지기."""
import re

import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.http import audit, auth, documents, health, reads, trash
from app.adapters.inbound.http.app import create_app
from app.application.audit.writer import Actor
from app.application.categories.read import CategoryQueries
from app.application.documents.service import DocumentService
from app.application.galaxy.read import GalaxyQueries
from app.application.documents.status import StatusQueries
from app.application.ingest.intake import IntakeService
from app.bootstrap.container import Container
from app.bootstrap.features import accounts as accounts_feature
from app.bootstrap.settings import load_settings
from tests.unit.accounts_fakes import AccountsUow, AccStore, FakeClock, FakeCodes, FakeHasher, FakeTokens
from tests.unit.fakes import FakeBlobs

BASE = {"host": "127.0.0.1:8000"}
POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}
AUTH_REQUIRED = {"error": {"code": "auth.required", "detail": {}}}


class FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *_):
        return None


class World:
    def __init__(self, mode, owner_status="setup_pending"):
        self.store = AccStore(owner_status)
        self.clock = FakeClock()
        self.blobs = FakeBlobs()
        c = Container(load_settings({}), connect=lambda: FakeConn())
        uow = lambda: AccountsUow(self.store)  # noqa: E731
        c.uow = uow
        c.provide("blob_store", self.blobs)
        c.provide("current_actor", lambda: Actor(kind="user", account_id=1, login_id="owner"))
        c.provide("intake_service", IntakeService(uow, self.blobs))
        c.provide("document_service", DocumentService(uow, self.blobs))
        c.provide("category_queries", CategoryQueries(uow))
        c.provide("galaxy_queries", GalaxyQueries(uow))
        c.provide("status_queries", StatusQueries(uow))
        accounts_feature.wire(c, environ={"GA_AUTH_MODE": mode}, hasher=FakeHasher(), tokens=FakeTokens(),
                              clock=self.clock, code_source=FakeCodes("ABCDEFGHJKMNPQRS"))
        self.app = create_app(c, [health, documents, reads, auth, audit, trash])

    def client(self):
        return TestClient(self.app, base_url="http://127.0.0.1:8000")


def get(c, path, **kw):
    return c.get(path, headers=BASE, **kw)


def post(c, path, json=None, headers=None, **kw):
    return c.post(path, headers=headers or POST, json=json, **kw)


def err(r):
    return r.json()["error"]["code"]


def upload(c, name="a.md", text=b"# hello"):
    r = c.post("/api/documents/files", headers=POST, files={"files": (name, text, "text/markdown")})
    assert r.status_code == 200, r.text
    return r.json()["items"][0]["document"]["id"]


@pytest.fixture
def acc():
    return World("accounts")


def finish_setup(w, capsys):
    """api 를 켜서(시작 처리) 로그에 나온 설정 코드로 소유자 설정을 끝낸 클라이언트를 돌려준다."""
    with w.client() as c:
        out = capsys.readouterr().out
        code = re.search(r"code: (\S+)", out).group(1)
    owner = w.client()
    assert post(owner, "/api/setup", {"setup_code": code, "password": "ownerpass1"}).status_code == 204
    return owner, code


def member_client(w, owner, login="kim", password="password1"):
    c = w.client()
    assert post(c, "/api/auth/register", {"login_id": login, "password": password}).status_code == 202
    rows = get(owner, "/api/admin/accounts").json()["items"]
    mid = next(r["id"] for r in rows if r["login_id"] == login)
    assert post(owner, f"/api/admin/accounts/{mid}/approve").status_code == 204
    assert post(c, "/api/auth/login", {"login_id": login, "password": password}).status_code == 204
    return c, mid


# ---- accounts 모드: 문지기 ----
@pytest.mark.parametrize("path", [
    "/api/documents", "/api/documents/1", "/api/documents/1/original", "/api/search?q=a", "/api/galaxy",
    "/api/categories", "/api/status", "/api/audit", "/api/trash", "/api/admin/accounts", "/api/jobs/1",
    "/api/anything-else",
])
def test_unauthenticated_requests_get_401_in_the_contract_shape(acc, path):
    r = get(acc.client(), path)
    assert r.status_code == 401 and r.json() == AUTH_REQUIRED


def test_unauthenticated_writes_are_refused_too(acc):
    c = acc.client()
    assert post(c, "/api/documents/memo", {"text": "x"}).status_code == 401
    assert c.post("/api/documents/files", headers=POST, files={"files": ("a.md", b"x")}).status_code == 401
    assert c.delete("/api/documents/1", headers=POST).status_code == 401
    assert post(c, "/api/trash/1/restore").status_code == 401 and acc.store.docs == {}


def test_a_forged_or_garbage_cookie_is_not_a_login(acc):
    c = acc.client()
    c.cookies.set("ga_session", "tok-1")  # 서버가 발급한 적 없는 값
    assert get(c, "/api/documents").status_code == 401


def test_public_paths_stay_open_without_login(acc):
    c = acc.client()
    assert get(c, "/api/health").status_code == 200
    assert get(c, "/api/session").json() == {"mode": "accounts", "setup_required": True, "user": None,
                                              "setup_owner_login_id": "owner"}
    assert post(c, "/api/auth/login", {"login_id": "x", "password": "y"}).status_code == 401
    assert err(post(c, "/api/setup", {"setup_code": "x", "password": "longenough"})) == "setup.bad_code"


def test_frontend_files_are_not_behind_the_gate(tmp_path):
    (tmp_path / "index.html").write_text("<html>INDEX</html>")
    w = World("accounts")
    # 같은 조립으로 화면 폴더만 켠 앱
    c = Container(load_settings({"FRONTEND_DIST": str(tmp_path)}), connect=lambda: FakeConn())
    c.uow = lambda: AccountsUow(w.store)
    c.provide("blob_store", w.blobs)
    c.provide("current_actor", lambda: None)
    accounts_feature.wire(c, environ={"GA_AUTH_MODE": "accounts"}, hasher=FakeHasher(), tokens=FakeTokens(),
                          clock=w.clock, code_source=FakeCodes())
    app = create_app(c, [health, auth])
    r = TestClient(app, base_url="http://127.0.0.1:8000").get("/", headers=BASE)
    assert r.status_code == 200 and "INDEX" in r.text


# ---- 최초 설정 ----
def test_setup_code_is_printed_once_at_start_and_only_its_hash_is_stored(acc, capsys):
    with acc.client():
        out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if "setup code" in line]
    assert len(lines) == 1 and "ABCD-EFGH-JKMN-PQRS" in lines[0]
    assert "ABCD" not in str(acc.store.setup_hash) and len(acc.store.setup_hash) == 64


def test_setup_flow_logs_in_with_a_httponly_lax_cookie(acc, capsys):
    owner, code = finish_setup(acc, capsys)
    s = get(owner, "/api/session").json()
    assert s == {"mode": "accounts", "setup_required": False, "user": {"id": 1, "login_id": "owner", "role": "owner"}}
    assert get(owner, "/api/documents").status_code == 200
    r = post(acc.client(), "/api/setup", {"setup_code": code, "password": "anotherpass1"})
    assert err(r) == "setup.bad_code" and r.status_code == 400  # 한 번 쓴 코드는 끝


def test_setup_cookie_attributes(acc, capsys):
    with acc.client():
        code = re.search(r"code: (\S+)", capsys.readouterr().out).group(1)
    r = post(acc.client(), "/api/setup", {"setup_code": code, "password": "ownerpass1"})
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" not in cookie and "ga_session=" in cookie
    secure = post(acc.client(), "/api/auth/login", {"login_id": "owner", "password": "ownerpass1"},
                  headers={**POST, "x-forwarded-proto": "https"})
    assert "Secure" in secure.headers["set-cookie"] and "HttpOnly" in secure.headers["set-cookie"]


def test_setup_failures(acc, capsys):
    with acc.client():
        code = re.search(r"code: (\S+)", capsys.readouterr().out).group(1)
    c = acc.client()
    r = post(c, "/api/setup", {"setup_code": "WRONG", "password": "ownerpass1"})
    assert (r.status_code, r.json()) == (400, {"error": {"code": "setup.bad_code", "detail": {}}})
    r = post(c, "/api/setup", {"setup_code": code, "password": "short"})
    assert (r.status_code, err(r)) == (400, "password.too_short")
    assert get(c, "/api/session").json()["setup_required"] is True
    assert post(c, "/api/setup", {"setup_code": code, "password": "longenough1"}).status_code == 204


# ---- 가입, 승인, 로그인 ----
def test_register_login_approve_cycle(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim = acc.client()
    assert post(kim, "/api/auth/register", {"login_id": "kim", "password": "password1"}).status_code == 202
    r = post(kim, "/api/auth/login", {"login_id": "kim", "password": "password1"})
    assert (r.status_code, err(r)) == (401, "auth.pending")
    assert get(kim, "/api/documents").status_code == 401  # 승인 전에는 주소를 알아도 자료가 안 보인다
    items = get(owner, "/api/admin/accounts").json()["items"]
    assert items[0]["login_id"] == "kim" and items[0]["status"] == "pending"
    assert post(owner, f"/api/admin/accounts/{items[0]['id']}/approve").status_code == 204
    assert post(kim, "/api/auth/login", {"login_id": "kim", "password": "password1"}).status_code == 204
    assert get(kim, "/api/session").json()["user"] == {"id": items[0]["id"], "login_id": "kim", "role": "member"}


def test_register_error_statuses(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    c = acc.client()
    assert post(c, "/api/auth/register", {"login_id": "kim", "password": "password1"}).status_code == 202
    r = post(c, "/api/auth/register", {"login_id": "kim", "password": "password1"})
    assert (r.status_code, err(r)) == (409, "auth.id_taken")
    r = post(c, "/api/auth/register", {"login_id": "owner", "password": "password1"})
    assert (r.status_code, err(r)) == (409, "auth.id_taken")
    r = post(c, "/api/auth/register", {"login_id": "lee", "password": "short"})
    assert (r.status_code, err(r)) == (400, "password.too_short")
    r = post(c, "/api/auth/register", {"login_id": "!", "password": "password1"})
    assert (r.status_code, err(r)) == (400, "auth.login_id_invalid")
    for i in range(19):
        assert post(c, "/api/auth/register", {"login_id": f"user{i:02d}", "password": "password1"}).status_code == 202
    r = post(c, "/api/auth/register", {"login_id": "last", "password": "password1"})
    assert (r.status_code, err(r)) == (429, "auth.too_many_requests")


def test_rejected_member_sees_rejected_and_can_ask_again(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim = acc.client()
    post(kim, "/api/auth/register", {"login_id": "kim", "password": "password1"})
    mid = get(owner, "/api/admin/accounts").json()["items"][0]["id"]
    assert post(owner, f"/api/admin/accounts/{mid}/reject").status_code == 204
    assert err(post(kim, "/api/auth/login", {"login_id": "kim", "password": "password1"})) == "auth.rejected"
    assert post(kim, "/api/auth/register", {"login_id": "kim", "password": "password2"}).status_code == 202
    assert get(owner, "/api/admin/accounts").json()["items"][0]["status"] == "pending"


def test_login_lockout_over_http_and_expired_session(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim, _ = member_client(acc, owner)
    bad = acc.client()
    for _ in range(4):
        assert err(post(bad, "/api/auth/login", {"login_id": "kim", "password": "nope-nope"})) == "auth.bad_credentials"
    r = post(bad, "/api/auth/login", {"login_id": "kim", "password": "nope-nope"})
    assert (r.status_code, err(r), r.json()["error"]["detail"]["retry_after_seconds"]) == (401, "auth.locked", 300)
    assert get(kim, "/api/documents").status_code == 200  # 이미 로그인한 세션은 그대로
    acc.clock.advance(hours=25)
    assert get(kim, "/api/documents").status_code == 401  # 24시간 안 쓰면 끝


def test_logout_clears_cookie_and_ends_the_session(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    assert post(owner, "/api/auth/logout").status_code == 204
    assert get(owner, "/api/documents").status_code == 401
    assert post(acc.client(), "/api/auth/logout").status_code == 204  # 로그인 안 한 채로도 오류 없음


def test_rejecting_an_active_member_ends_their_sessions(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim, mid = member_client(acc, owner)
    assert get(kim, "/api/documents").status_code == 200
    assert post(owner, f"/api/admin/accounts/{mid}/reject").status_code == 204
    assert get(kim, "/api/documents").status_code == 401


# ---- 권한 ----
def test_member_gets_403_on_admin_endpoints_and_purge_but_can_use_everything_else(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim, _ = member_client(acc, owner)
    r = get(kim, "/api/admin/accounts")
    assert (r.status_code, r.json()) == (403, {"error": {"code": "auth.forbidden", "detail": {}}})
    assert post(kim, "/api/admin/accounts/1/approve").status_code == 403
    assert post(kim, "/api/admin/accounts/1/reject").status_code == 403
    doc = upload(kim)
    assert kim.delete(f"/api/documents/{doc}", headers=POST).status_code == 204
    assert get(kim, "/api/trash").status_code == 200 and get(kim, "/api/audit").status_code == 200
    assert kim.delete(f"/api/trash/{doc}", headers=POST).status_code == 403
    assert post(kim, f"/api/trash/{doc}/restore").status_code == 200
    assert get(kim, "/api/search?q=a").status_code in (200, 404)  # 검색 주소는 다른 줄기에서 온다. 로그인은 통과했다
    assert get(kim, "/api/galaxy").status_code == 200 and get(kim, "/api/categories").status_code == 200


def test_uploads_record_the_real_uploader_and_share_everything(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim, kim_id = member_client(acc, owner)
    mine, theirs = upload(kim, "k.md", b"kim's"), upload(owner, "o.md", b"owner's")
    assert get(owner, f"/api/documents/{mine}").json()["uploaded_by"] == {"id": kim_id, "login_id": "kim"} or \
        get(owner, f"/api/documents/{mine}").json()["uploaded_by"]["id"] == kim_id
    assert get(owner, f"/api/documents/{theirs}").json()["uploaded_by"]["id"] == 1
    assert get(kim, f"/api/documents/{theirs}").status_code == 200  # FR54
    assert {i["id"] for i in get(kim, "/api/documents").json()["items"]} == {mine, theirs}
    created = [a for a in acc.store.audit if a["action"] == "document.created"]
    assert {a["actor_login_id"] for a in created} == {"kim", "owner"}


# ---- 휴지통 ----
def test_trash_flow_over_http(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    doc = upload(owner)
    assert owner.delete(f"/api/documents/{doc}", headers=POST).status_code == 204
    assert get(owner, f"/api/documents/{doc}").status_code == 404
    item = get(owner, "/api/trash").json()["items"][0]
    assert item["id"] == doc and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", item["purge_at"])
    r = post(owner, f"/api/trash/{doc}/restore")
    assert r.status_code == 200 and r.json()["id"] == doc and r.json()["restore_detail"]["category_changed"] is False
    assert get(owner, f"/api/documents/{doc}").status_code == 200
    owner.delete(f"/api/documents/{doc}", headers=POST)
    assert owner.delete(f"/api/trash/{doc}", headers=POST).status_code == 204
    assert get(owner, "/api/trash").json() == {"items": []}
    assert err(post(owner, f"/api/trash/{doc}/restore")) == "document.not_found"
    assert not acc.blobs.files


# ---- 변경 로그 ----
def test_account_events_are_in_the_audit_log_with_the_acting_account(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim, mid = member_client(acc, owner)
    bad = acc.client()
    for _ in range(5):
        post(bad, "/api/auth/login", {"login_id": "kim", "password": "nope-nope"})
    post(owner, f"/api/admin/accounts/{mid}/reject")
    items = get(owner, "/api/audit?limit=200").json()["items"]
    by_action = {i["action"]: i for i in items}
    assert {"account.setup_completed", "account.requested", "account.approved", "account.login_locked",
            "account.rejected"} <= set(by_action)
    assert by_action["account.requested"]["actor"]["login_id"] == "kim"
    assert by_action["account.approved"]["actor"]["login_id"] == "owner"
    assert by_action["account.rejected"]["target"] == {"type": "account", "id": mid, "title": "kim"}
    assert by_action["account.login_locked"]["actor"]["login_id"] == "kim"
    assert items[0]["id"] > items[-1]["id"]  # 최근 것부터


def test_audit_endpoint_filters_and_paging(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    kim, _ = member_client(acc, owner)
    d1 = upload(kim, "a.md", b"1")
    upload(owner, "b.md", b"2")
    r = get(owner, f"/api/audit?document_id={d1}").json()
    assert [i["action"] for i in r["items"]] == ["document.created"] and r["items"][0]["actor"]["login_id"] == "kim"
    assert {i["actor"]["login_id"] for i in get(owner, "/api/audit?login_id=kim").json()["items"]} == {"kim"}
    assert {i["action"] for i in get(kim, "/api/audit?action=account.approved").json()["items"]} == {"account.approved"}
    assert err(get(owner, "/api/audit?actor=robot")) == "audit.invalid"
    page = get(owner, "/api/audit?limit=2").json()
    nxt = get(owner, f"/api/audit?limit=2&cursor={page['next_cursor']}").json()
    assert page["next_cursor"] and {i["id"] for i in page["items"]}.isdisjoint({i["id"] for i in nxt["items"]})


@pytest.mark.parametrize("method", ["put", "patch", "delete", "post"])
def test_no_endpoint_can_change_or_delete_audit_entries(acc, capsys, method):
    owner, _ = finish_setup(acc, capsys)
    n = len(acc.store.audit)
    for path in ("/api/audit", "/api/audit/1"):
        r = getattr(owner, method)(path, headers=POST)
        assert r.status_code in (404, 405)
    assert len(acc.store.audit) == n


# ---- include_descendants ----
def test_include_descendants_query(acc, capsys):
    owner, _ = finish_setup(acc, capsys)
    acc.store.categories[3] = {**acc.store.categories[2], "id": 3, "parent_id": 2}
    a, b = upload(owner, "a.md", b"1"), upload(owner, "b.md", b"2")
    acc.store.docs[a]["category_id"], acc.store.docs[b]["category_id"] = 2, 3
    assert [i["id"] for i in get(owner, "/api/documents?category_id=2").json()["items"]] == [a]
    both = get(owner, "/api/documents?category_id=2&include_descendants=true").json()
    assert sorted(i["id"] for i in both["items"]) == [a, b] and both["total"] == 2


# ---- single_owner 모드는 그대로 ----
@pytest.fixture
def single():
    return World("single_owner", owner_status="setup_pending")


def test_single_owner_needs_no_login_and_reports_the_owner(single):
    c = single.client()
    assert get(c, "/api/documents").status_code == 200 and get(c, "/api/galaxy").status_code == 200
    assert get(c, "/api/session").json() == {"mode": "single_owner", "setup_required": False,
                                              "user": {"id": 1, "login_id": "owner", "role": "owner"}}
    assert get(c, "/api/anything-else").status_code == 404  # 문지기가 없다


def test_single_owner_attributes_everything_to_the_owner_and_owner_can_purge(single):
    c = single.client()
    doc = upload(c)
    assert get(c, f"/api/documents/{doc}").json()["uploaded_by"]["id"] == 1
    c.delete(f"/api/documents/{doc}", headers=POST)
    assert c.delete(f"/api/trash/{doc}", headers=POST).status_code == 204
    assert {a["actor_login_id"] for a in single.store.audit} == {"owner"}
    assert get(c, "/api/audit").status_code == 200 and get(c, "/api/trash").status_code == 200


def test_single_owner_has_no_login_setup_or_registration(single):
    c = single.client()
    for path, body in (("/api/auth/register", {"login_id": "kim", "password": "password1"}),
                       ("/api/auth/login", {"login_id": "owner", "password": "x"})):
        r = post(c, path, body)
        assert (r.status_code, err(r)) == (404, "auth.mode_disabled")
    assert err(post(c, "/api/setup", {"setup_code": "x", "password": "longenough"})) == "setup.bad_code"
    assert single.store.setup_hash is None


def test_unknown_mode_fails_fast():
    with pytest.raises(ValueError):
        World("accountz")
