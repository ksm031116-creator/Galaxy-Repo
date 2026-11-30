"""GET /api/session: 1단계는 소유자 한 명 모드 (API 약속 "계정")."""
from fastapi.testclient import TestClient

from app.adapters.inbound.http import session
from app.adapters.inbound.http.app import create_app
from app.application.audit.writer import Actor
from app.bootstrap.container import Container
from app.bootstrap.settings import load_settings

HOST = {"host": "127.0.0.1:8000"}


def client(actor):
    c = Container(load_settings({}), connect=lambda: None)
    c.provide("current_actor", lambda: actor)
    return TestClient(create_app(c, [session]), base_url="http://127.0.0.1:8000")


def test_single_owner_session():
    r = client(Actor(kind="user", account_id=1, login_id="owner")).get("/api/session", headers=HOST)
    assert r.status_code == 200
    assert r.json() == {"mode": "single_owner", "setup_required": False,
                        "user": {"id": 1, "login_id": "owner", "role": "owner"}}


def test_without_an_owner_row_user_is_null():
    r = client(Actor(kind="user", account_id=None, login_id=None)).get("/api/session", headers=HOST)
    assert r.json()["user"] is None
