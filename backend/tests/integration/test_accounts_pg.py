"""계정·휴지통·변경 로그: 진짜 PostgreSQL 저장소와 accounts 모드 앱 전체."""
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app.adapters.inbound.http.app import create_app
from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.adapters.outbound.postgres.owner import ensure_owner
from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings

POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}
BASE = {"host": "127.0.0.1:8000"}
NOW = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def migrated_url():
    """변경 로그는 지울 수 없으므로 이 파일은 자기만의 데이터베이스를 쓴다(다른 시험과 섞이지 않게)."""
    admin = os.environ.get("TEST_ADMIN_DATABASE_URL")
    if not admin:
        pytest.skip("TEST_ADMIN_DATABASE_URL is not set (run: scripts/test.sh integration)")
    name = "test_acc_" + uuid.uuid4().hex[:10]
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.rsplit("/", 1)[0] + "/" + name
    upgrade_to_head(url)
    yield url
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def reset(url):
    with psycopg.connect(url) as c:
        c.execute("DELETE FROM sessions")
        c.execute("DELETE FROM jobs")
        c.execute("DELETE FROM documents")
        c.execute("DELETE FROM app_settings")
        c.execute("DELETE FROM accounts WHERE role <> 'owner'")
        ensure_owner(c, "owner")
        c.execute("UPDATE accounts SET status='setup_pending', password_hash=NULL, failed_logins=0, locked_until=NULL")
        c.execute("DELETE FROM categories WHERE description <> 'uncategorized'")
        c.commit()


@pytest.fixture
def uow(migrated_url):
    reset(migrated_url)
    return lambda: PostgresUnitOfWork(lambda: psycopg.connect(migrated_url), REPOSITORY_FACTORIES)


# ---- 마이그레이션과 저장소 ----
def test_sessions_table_and_head_revision(migrated_url):
    with psycopg.connect(migrated_url) as c:
        cols = {r[0] for r in c.execute("SELECT column_name FROM information_schema.columns "
                                        "WHERE table_name='sessions'").fetchall()}
        assert cols == {"token_hash", "account_id", "created_at", "last_seen_at", "expires_at"}
        assert c.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0011"  # 0010 sessions 뒤에 0011 papers


def test_account_repository_roundtrip(uow):
    with uow() as u:
        a = u.accounts
        owner = a.get_owner()
        assert owner["status"] == "setup_pending" and owner["password_hash"] is None
        kim = a.create_pending("Kim", "hash1", NOW)
        assert a.find_by_login("KIM")["id"] == kim and a.count_pending() == 1
        assert a.create_pending("Kim", "hash2", NOW) is None  # 같은 ID 는 새 줄을 만들지 않는다
        a.record_failure(kim, 3, NOW)
        assert a.get(kim)["failed_logins"] == 3 and a.get(kim)["locked_until"] == NOW
        a.reset_failures(kim)
        a.set_status(kim, "rejected")
        a.reset_to_pending(kim, "hash3")
        row = a.get(kim)
        assert (row["status"], row["password_hash"]) == ("pending", "hash3")
        assert a.list_all()[0]["login_id"] == "Kim"  # 대기 먼저


def test_setup_hash_roundtrip_and_owner_completion_keeps_the_row(uow):
    with uow() as u:
        owner_id = u.accounts.get_owner()["id"]
        assert u.accounts.get_setup_hash() is None
        u.accounts.set_setup_hash("abc")
        u.accounts.set_setup_hash("def")
        assert u.accounts.get_setup_hash() == "def"
        u.accounts.complete_owner_setup(owner_id, "pw")
        u.accounts.clear_setup_hash()
        owner = u.accounts.get_owner()
        assert owner["id"] == owner_id and owner["status"] == "approved" and u.accounts.get_setup_hash() is None


def test_session_repository(uow):
    with uow() as u:
        owner_id = u.accounts.get_owner()["id"]
        u.sessions.create("h1", owner_id, NOW, NOW + timedelta(hours=24))
        u.sessions.create("h2", owner_id, NOW, NOW + timedelta(hours=24))
        got = u.sessions.get("h1")
        assert (got["login_id"], got["role"], got["status"]) == ("owner", "owner", "setup_pending")
        u.sessions.touch("h1", NOW + timedelta(hours=1), NOW + timedelta(hours=25))
        assert u.sessions.get("h1")["expires_at"] == NOW + timedelta(hours=25)
        u.sessions.delete("h1")
        assert u.sessions.get("h1") is None and u.sessions.get("h2")
        u.sessions.delete_for_account(owner_id)
        assert u.sessions.get("h2") is None


def test_second_owner_is_impossible_in_the_database(uow):
    with uow() as u, pytest.raises(psycopg.errors.UniqueViolation):
        u._conn.execute("INSERT INTO accounts (login_id, role, status) VALUES ('boss', 'owner', 'approved')")


def test_category_tree_descendants_and_graph(uow):
    with uow() as u:
        c = u._conn
        a = c.execute("INSERT INTO categories (name) VALUES ('A') RETURNING id").fetchone()[0]
        b = c.execute("INSERT INTO categories (name, parent_id) VALUES ('B', %s) RETURNING id", (a,)).fetchone()[0]
        d = c.execute("INSERT INTO categories (name, parent_id, deleted_at) VALUES ('D', %s, now()) RETURNING id",
                      (a,)).fetchone()[0]
        assert u.category_tree.descendants(a) == sorted([a, b])
        g = u.category_tree.graph()
        assert g[d]["deleted"] is True and g[b]["parent_id"] == a and g[a]["deleted"] is False
        assert g[u.trash.uncategorized_id()]["deleted"] is False


def test_audit_read_filters_and_audit_stays_append_only(uow):
    with uow() as u:
        for who, act, tid in (("owner", "document.created", 7), ("kim", "document.deleted", 7),
                              ("kim", "account.requested", 9)):
            u.audit.append(actor_kind="user", actor_account_id=1, actor_login_id=who, on_behalf_of=None, action=act,
                           target_type="document" if tid == 7 else "account", target_id=tid, target_title="t",
                           detail={"k": 1})
        rows = u.audit_read.list(login_id="kim")
        assert [r["action"] for r in rows] == ["account.requested", "document.deleted"]
        assert [r["action"] for r in u.audit_read.list(document_id=7)] == ["document.deleted", "document.created"]
        first = rows[0]["id"]
        assert all(r["id"] < first for r in u.audit_read.list(before_id=first))
    with pytest.raises(psycopg.errors.RestrictViolation), uow() as u2:
        u2._conn.execute("DELETE FROM audit_log")


# ---- accounts 모드 앱 전체 ----
@pytest.fixture
def system(migrated_url, tmp_path, monkeypatch):
    reset(migrated_url)
    monkeypatch.setenv("GA_EMBEDDER", "fake")
    monkeypatch.setenv("GA_AUTH_MODE", "accounts")
    env = {"DATABASE_URL": migrated_url, "ORIGINALS_DIR": str(tmp_path / "orig"), "MODELS_DIR": str(tmp_path / "m")}
    app = create_app(build_container(load_settings(env)))

    class S:
        pass

    s = S()
    s.url, s.orig = migrated_url, tmp_path / "orig"
    s.client = lambda: TestClient(app, base_url="http://127.0.0.1:8000")
    return s


def start_and_setup(system, capsys):
    with system.client():
        code = re.search(r"code: (\S+)", capsys.readouterr().out).group(1)
    owner = system.client()
    assert owner.post("/api/setup", headers=POST, json={"setup_code": code, "password": "ownerpass1"}).status_code == 204
    return owner, code


def test_full_accounts_flow_on_postgres(system, capsys):
    with system.client():
        code = re.search(r"code: (\S+)", capsys.readouterr().out).group(1)
    with psycopg.connect(system.url) as c:  # 코드는 저장되지 않고 지문만 있다
        stored = c.execute("SELECT value #>> '{}' FROM app_settings WHERE key='auth.setup_code_hash'").fetchone()[0]
        assert len(stored) == 64 and code not in stored
    anon, owner, kim = system.client(), system.client(), system.client()
    assert anon.get("/api/documents", headers=BASE).json() == {"error": {"code": "auth.required", "detail": {}}}
    assert anon.get("/api/galaxy", headers=BASE).status_code == 401
    assert owner.post("/api/setup", headers=POST, json={"setup_code": "WRONG", "password": "ownerpass1"}).status_code == 400
    assert owner.post("/api/setup", headers=POST, json={"setup_code": code, "password": "ownerpass1"}).status_code == 204
    with psycopg.connect(system.url) as c:
        assert c.execute("SELECT count(*) FROM accounts WHERE role='owner'").fetchone()[0] == 1
        assert c.execute("SELECT count(*) FROM app_settings WHERE key='auth.setup_code_hash'").fetchone()[0] == 0
        assert c.execute("SELECT password_hash FROM accounts WHERE role='owner'").fetchone()[0].startswith("$argon2id$")
    assert owner.post("/api/setup", headers=POST, json={"setup_code": code, "password": "x" * 9}).status_code == 400
    assert kim.post("/api/auth/register", headers=POST, json={"login_id": "kim", "password": "password1"}).status_code == 202
    assert kim.post("/api/auth/register", headers=POST, json={"login_id": "KIM", "password": "password1"}).status_code == 409
    r = kim.post("/api/auth/login", headers=POST, json={"login_id": "kim", "password": "password1"})
    assert r.json()["error"]["code"] == "auth.pending"
    kid = next(i["id"] for i in owner.get("/api/admin/accounts", headers=BASE).json()["items"] if i["login_id"] == "kim")
    assert owner.post(f"/api/admin/accounts/{kid}/approve", headers=POST).status_code == 204
    assert kim.post("/api/auth/login", headers=POST, json={"login_id": "kim", "password": "password1"}).status_code == 204
    assert kim.get("/api/admin/accounts", headers=BASE).status_code == 403
    up = kim.post("/api/documents/files", headers=POST, files={"files": ("a.md", b"# hi", "text/markdown")}).json()
    doc = up["items"][0]["document"]
    assert doc["uploaded_by"] == {"id": kid, "login_id": "kim"}
    assert anon.get(f"/api/documents/{doc['id']}/original", headers=BASE).status_code == 401
    with psycopg.connect(system.url) as c:
        cat = c.execute("INSERT INTO categories (name) VALUES ('임시') RETURNING id").fetchone()[0]
        c.execute("UPDATE documents SET category_id=%s WHERE id=%s", (cat, doc["id"]))
        c.commit()
    assert kim.delete(f"/api/documents/{doc['id']}", headers=POST).status_code == 204
    assert kim.get(f"/api/documents/{doc['id']}", headers=BASE).status_code == 404
    item = kim.get("/api/trash", headers=BASE).json()["items"][0]
    assert item["id"] == doc["id"] and item["purge_at"].endswith("Z")
    with psycopg.connect(system.url) as c:
        c.execute("UPDATE categories SET deleted_at = now() WHERE id=%s", (cat,))
        c.commit()
    r = kim.post(f"/api/trash/{doc['id']}/restore", headers=POST)
    assert r.status_code == 200 and r.json()["restore_detail"]["reason"] == "uncategorized"
    assert r.json()["category"]["name"] == "미분류"
    with psycopg.connect(system.url) as c:
        job = c.execute("SELECT kind, payload FROM jobs WHERE document_id=%s AND kind='reindex'", (doc["id"],)).fetchone()
        assert job[0] == "reindex" and job[1]["scope"] == "all"
    kim.delete(f"/api/documents/{doc['id']}", headers=POST)
    assert kim.delete(f"/api/trash/{doc['id']}", headers=POST).status_code == 403
    assert owner.delete(f"/api/trash/{doc['id']}", headers=POST).status_code == 204
    assert not [p for p in system.orig.rglob("*") if p.is_file()]
    log = owner.get("/api/audit?limit=200", headers=BASE).json()["items"]
    actions = [i["action"] for i in log]
    for a in ("account.setup_completed", "account.requested", "account.approved", "document.created",
              "document.deleted", "document.restored", "document.purged"):
        assert a in actions
    purged = next(i for i in log if i["action"] == "document.purged")
    assert purged["target"]["title"] == "a" and purged["actor"]["login_id"] == "owner"
    only = owner.get(f"/api/audit?document_id={doc['id']}", headers=BASE).json()["items"]
    assert only[0]["action"] == "document.purged" and only[-1]["action"] == "document.created"
    assert kim.post("/api/auth/logout", headers=POST).status_code == 204
    assert kim.get("/api/documents", headers=BASE).status_code == 401
    with psycopg.connect(system.url) as c:
        assert c.execute("SELECT count(*) FROM sessions s JOIN accounts a ON a.id=s.account_id "
                         "WHERE a.login_id='kim'").fetchone()[0] == 0


def test_include_descendants_on_postgres(system, capsys):
    owner, _ = start_and_setup(system, capsys)
    ids = []
    for n in ("a", "b", "c"):
        r = owner.post("/api/documents/files", headers=POST, files={"files": (f"{n}.md", n.encode(), "text/markdown")})
        ids.append(r.json()["items"][0]["document"]["id"])
    with psycopg.connect(system.url) as c:
        top = c.execute("INSERT INTO categories (name) VALUES ('top') RETURNING id").fetchone()[0]
        sub = c.execute("INSERT INTO categories (name, parent_id) VALUES ('sub', %s) RETURNING id", (top,)).fetchone()[0]
        c.execute("UPDATE documents SET category_id=%s WHERE id=%s", (top, ids[0]))
        c.execute("UPDATE documents SET category_id=%s WHERE id=%s", (sub, ids[1]))
        c.commit()
    one = owner.get(f"/api/documents?category_id={top}", headers=BASE).json()
    both = owner.get(f"/api/documents?category_id={top}&include_descendants=true", headers=BASE).json()
    assert [i["id"] for i in one["items"]] == [ids[0]]
    assert sorted(i["id"] for i in both["items"]) == sorted(ids[:2]) and both["total"] == 2


def test_member_lockout_persists_in_postgres(system, capsys):
    owner, _ = start_and_setup(system, capsys)
    kim = system.client()
    kim.post("/api/auth/register", headers=POST, json={"login_id": "kim", "password": "password1"})
    kid = owner.get("/api/admin/accounts", headers=BASE).json()["items"][0]["id"]
    owner.post(f"/api/admin/accounts/{kid}/approve", headers=POST)
    bad = {"login_id": "kim", "password": "nope-nope"}
    codes = [kim.post("/api/auth/login", headers=POST, json=bad).json()["error"]["code"] for _ in range(5)]
    assert codes == ["auth.bad_credentials"] * 4 + ["auth.locked"]
    good = kim.post("/api/auth/login", headers=POST, json={"login_id": "kim", "password": "password1"})
    assert good.json()["error"]["code"] == "auth.locked"
    with psycopg.connect(system.url) as c:
        assert c.execute("SELECT locked_until > now() FROM accounts WHERE login_id='kim'").fetchone()[0] is True
        assert c.execute("SELECT count(*) FROM audit_log WHERE action='account.login_locked'").fetchone()[0] == 1
