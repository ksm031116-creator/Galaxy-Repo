"""고른 카테고리에 바로 든 자료만 주는 나무 (`GET /api/yggdrasil/tree?direct_category_ids=...`, PostgreSQL + 진짜 앱)."""
import psycopg
from fastapi.testclient import TestClient

from app.adapters.inbound.http.app import create_app
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings
from tests.integration.ygg_support import GET, POST, ygg  # noqa: F401


def _category(ygg, name, parent=None, depth=1, color=3):
    return ygg.q("INSERT INTO categories (parent_id, name, depth, created_by_kind, color_index) "
                 "VALUES (%s, %s, %s, 'user', %s) RETURNING id", parent, name, depth, color)[0][0]


def _move(ygg, category_id, doc_ids):
    with psycopg.connect(ygg.url) as c:
        c.execute("UPDATE documents SET category_id = %s WHERE id = ANY(%s)", (category_id, doc_ids))


def _revise(ygg, doc_id, name, data):
    assert ygg.client.post(f"/api/documents/{doc_id}/revisions", headers=POST,
                           files={"file": (name, data)}).status_code == 200


def _tree(ygg, **params):
    r = ygg.client.get("/api/yggdrasil/tree", params=params, headers=GET)
    assert r.status_code == 200, r.text
    return r.json()


def _branches(tree):
    return {b["category"]["id"]: [d["document"]["id"] for d in b["documents"]] for b in tree["branches"]}


def test_direct_ids_give_each_category_its_own_documents_with_a_cap(ygg):
    top_doc = ygg.upload("top.md", "# 맨 위\n".encode())
    mid_many = ygg.upload("many.py", b"print(1)\n")
    mid_few = ygg.upload("few.py", b"print('few')\n")
    leaf_doc = ygg.upload("leaf.py", b"print('leaf')\n")
    gone = ygg.upload("gone.md", "# 지울 것\n".encode())
    lost = ygg.upload("lost.md", "# 지운 카테고리\n".encode())
    ygg.settle()
    _revise(ygg, mid_many, "many.py", b"print(2)\n")
    ygg.settle()
    _revise(ygg, mid_many, "many.py", b"print(3)\n")
    ygg.settle()
    top = _category(ygg, "학습", color=1)
    mid = _category(ygg, "생성형 AI", top, 2, color=4)
    leaf = _category(ygg, "기말 과제", mid, 3, color=5)
    dead = _category(ygg, "지운 칸", top, 2)
    _move(ygg, top, [top_doc])
    _move(ygg, mid, [mid_many, mid_few])
    _move(ygg, leaf, [leaf_doc, gone])
    _move(ygg, dead, [lost])
    ygg.q("UPDATE categories SET deleted_at = now() WHERE id = %s RETURNING id", dead)
    assert ygg.client.delete(f"/api/documents/{gone}", headers=POST).status_code == 204

    ids = f"{leaf},{mid},{dead},999999,{mid}"
    tree = _tree(ygg, direct_category_ids=ids, max_per_category=1, category_id=999999, max_documents=1)
    assert _branches(tree) == {mid: [mid_many], leaf: [leaf_doc]}  # 변경이 많은 쪽, 아래 카테고리 자료는 섞이지 않음
    assert [b["category"] for b in tree["branches"]] == [{"id": mid, "name": "생성형 AI", "color_index": 4},
                                                         {"id": leaf, "name": "기말 과제", "color_index": 5}]
    assert (tree["total_documents"], tree["shown_documents"]) == (3, 2)
    many = tree["branches"][0]["documents"][0]
    assert many["document"]["category_path"] == ["학습", "생성형 AI"] and many["total_commits"] >= 3
    leaf_entry = tree["branches"][1]["documents"][0]
    assert leaf_entry["document"]["category_path"] == ["학습", "생성형 AI", "기말 과제"]
    assert set(tree) == {"generated_at", "total_documents", "shown_documents", "branches", "storage"}

    full = _tree(ygg, direct_category_ids=f"{mid},{leaf}", limit_per_document=1)
    assert _branches(full) == {mid: sorted([mid_many, mid_few]), leaf: [leaf_doc]}
    assert all(len(d["commits"]) == 1 for b in full["branches"] for d in b["documents"])
    only_top = _tree(ygg, direct_category_ids=str(top))
    assert _branches(only_top) == {top: [top_doc]}
    assert _tree(ygg, direct_category_ids=str(dead))["branches"] == []

    plain = _tree(ygg, category_id=mid)  # 값이 없으면 지금처럼 아래 카테고리까지
    assert sorted(i for docs in _branches(plain).values() for i in docs) == sorted([mid_many, mid_few, leaf_doc])

    for bad in ("x", ",".join(str(i) for i in range(1, 52))):
        r = ygg.client.get("/api/yggdrasil/tree", params={"direct_category_ids": bad}, headers=GET)
        assert r.status_code == 400 and r.json()["error"]["code"] == "request.invalid"


def test_direct_tree_needs_a_login_in_accounts_mode(ygg, monkeypatch):
    monkeypatch.setenv("GA_AUTH_MODE", "accounts")
    container = build_container(load_settings({"DATABASE_URL": ygg.url, "ORIGINALS_DIR": str(ygg.tmp / "orig"),
                                               "MODELS_DIR": str(ygg.tmp / "m")}))
    anon = TestClient(create_app(container), base_url="http://127.0.0.1:8000")
    r = anon.get("/api/yggdrasil/tree", params={"direct_category_ids": "1,2"}, headers=GET)
    assert r.status_code == 401 and r.json()["error"]["code"] == "auth.required"
