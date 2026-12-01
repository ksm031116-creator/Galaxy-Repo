"""Yggdrasil 첫 화면의 카테고리별 자료 수·변경 수 (`GET /api/yggdrasil/overview`, PostgreSQL + 진짜 앱)."""
import psycopg
from fastapi.testclient import TestClient

from app.adapters.inbound.http.app import create_app
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings
from tests.integration.ygg_support import GET, POST, ygg  # noqa: F401

KEYS = {"id", "parent_id", "name", "color_index", "documents", "commits"}


def _category(ygg, name, parent=None, depth=1):
    return ygg.q("INSERT INTO categories (parent_id, name, depth, created_by_kind, color_index) "
                 "VALUES (%s, %s, %s, 'user', 3) RETURNING id", parent, name, depth)[0][0]


def _move(ygg, category_id, doc_ids):
    with psycopg.connect(ygg.url) as c:
        c.execute("UPDATE documents SET category_id = %s WHERE id = ANY(%s)", (category_id, doc_ids))


def _log_count(client, category_id):
    """변경 목록을 끝까지 넘겨 받은 건수."""
    n, cursor = 0, None
    while True:
        params = {"category_id": category_id, "limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get("/api/yggdrasil/log", params=params, headers=GET).json()
        n += len(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            return n


def test_overview_counts_three_levels_and_matches_the_log(ygg):
    a = ygg.upload("a.py", b"print('a')\n")
    b = ygg.upload("b.py", b"print('b')\n")
    c = ygg.upload("c.md", "# 메모\n\n본문\n".encode())
    gone = ygg.upload("gone.md", "# 지울 것\n".encode())
    ygg.settle()
    assert ygg.client.post(f"/api/documents/{a}/revisions", headers=POST,
                           files={"file": ("a.py", b"print('a2')\n")}).status_code == 200
    ygg.settle()
    top = _category(ygg, "학습")
    mid = _category(ygg, "생성형 AI", top, 2)
    leaf = _category(ygg, "기말 과제", mid, 3)
    empty = _category(ygg, "빈 칸", top, 2)
    _move(ygg, leaf, [a, gone])
    _move(ygg, mid, [b])
    _move(ygg, top, [c])
    assert ygg.client.delete(f"/api/documents/{gone}", headers=POST).status_code == 204

    r = ygg.client.get("/api/yggdrasil/overview", headers=GET)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"generated_at", "categories"} and body["generated_at"].endswith("Z")
    cats = body["categories"]
    assert all(set(x) == KEYS for x in cats)
    live = [row[0] for row in ygg.q("SELECT id FROM categories WHERE deleted_at IS NULL ORDER BY id")]
    assert [x["id"] for x in cats] == live
    by_id = {x["id"]: x for x in cats}
    assert [by_id[i]["documents"] for i in (top, mid, leaf, empty)] == [3, 2, 1, 0]
    assert by_id[empty]["commits"] == 0 and by_id[leaf]["parent_id"] == mid
    for x in cats:
        assert x["commits"] == _log_count(ygg.client, x["id"]), x
        tree = ygg.client.get("/api/yggdrasil/tree", params={"category_id": x["id"], "max_documents": 1000},
                              headers=GET).json()
        assert x["commits"] == sum(d["total_commits"] for br in tree["branches"] for d in br["documents"])
        assert x["documents"] == tree["total_documents"]


def test_overview_needs_a_login_in_accounts_mode(ygg, monkeypatch):
    monkeypatch.setenv("GA_AUTH_MODE", "accounts")
    container = build_container(load_settings({"DATABASE_URL": ygg.url, "ORIGINALS_DIR": str(ygg.tmp / "orig"),
                                               "MODELS_DIR": str(ygg.tmp / "m")}))
    anon = TestClient(create_app(container), base_url="http://127.0.0.1:8000")
    r = anon.get("/api/yggdrasil/overview", headers=GET)
    assert r.status_code == 401 and r.json()["error"]["code"] == "auth.required"
