"""DELETE /api/categories/{id}: 상태 번호와 오류 모양(API_CONTRACT 카테고리 지우기)."""
import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.http import categories, health
from app.adapters.inbound.http.app import create_app
from app.application.audit.writer import Actor
from app.application.categories.delete import CategoryDeleteService
from app.bootstrap.container import Container
from app.bootstrap.settings import load_settings
from tests.unit.accounts_fakes import AccStore
from tests.unit.application.test_category_delete import Uow

POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}


class FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *_):
        return None


def make_client(role):
    store = AccStore("approved")
    store.categories[3] = {**store.categories[2], "id": 3, "name": "하위", "parent_id": 2}
    c = Container(load_settings({}), connect=lambda: FakeConn())
    c.uow = lambda: Uow(store)
    c.provide("current_actor", lambda: Actor(kind="user", account_id=1, login_id="u", role=role))
    c.provide("category_delete_service", CategoryDeleteService(c.uow))
    return TestClient(create_app(c, [health, categories]), base_url="http://127.0.0.1:8000"), store


def delete(client, cid):
    return client.delete(f"/api/categories/{cid}", headers=POST)


def code(r):
    return r.json()["error"]["code"]


def test_owner_deletes_and_gets_204_with_no_body():
    client, store = make_client("owner")
    r = delete(client, 2)
    assert r.status_code == 204 and r.content == b""
    assert store.categories[2]["deleted_at"] and store.categories[3]["deleted_at"]


def test_member_gets_403_forbidden():
    client, _ = make_client("member")
    r = delete(client, 2)
    assert r.status_code == 403 and code(r) == "auth.forbidden"


def test_unknown_and_repeated_deletes_are_404():
    client, _ = make_client("owner")
    assert delete(client, 999).status_code == 404
    assert delete(client, 2).status_code == 204
    r = delete(client, 2)
    assert r.status_code == 404 and code(r) == "category.not_found"


def test_uncategorized_is_409_protected():
    client, _ = make_client("owner")
    r = delete(client, 1)
    assert r.status_code == 409 and code(r) == "category.protected"


@pytest.mark.parametrize("n", [1, 3])
def test_live_documents_give_409_not_empty_with_the_count_in_detail(n):
    client, store = make_client("owner")
    for i in range(n):
        store.docs[i + 1] = {"id": i + 1, "category_id": 3, "deleted_at": None}
    r = delete(client, 2)
    assert r.status_code == 409 and code(r) == "category.not_empty"
    assert r.json()["error"]["detail"] == {"document_count": n}
