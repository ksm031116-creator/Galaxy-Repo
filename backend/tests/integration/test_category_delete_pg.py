"""카테고리 지우기(FR18) 끝까지: PostgreSQL + 진짜 FastAPI 앱 + 대본대로 답하는 가짜 `claude`.

마케팅 > 브랜딩 사례를 AI 정리로 만들고 -> 자료가 있어 지우기 409 -> 자료를 휴지통으로 -> 맨 위 마케팅 지우기 204
-> 목록·은하·나무에 없음 -> 휴지통의 자료를 되살리면 미분류. 진짜 Claude는 부르지 않는다.
"""
import json

import psycopg
from fastapi.testclient import TestClient

from app.adapters.inbound.http.app import create_app
from app.adapters.inbound.worker.main import build_worker
from app.adapters.outbound.postgres.owner import ensure_owner
from app.application.ports.ingest import ProcessResult
from app.bootstrap.container import build_container
from app.bootstrap.features import search_ai
from app.bootstrap.settings import load_settings
from tests.integration.fresh_db import own_db_url  # noqa: F401

GET = {"host": "127.0.0.1:8000"}
POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}
BODY = "# 브랜드 사례\n\n리뉴얼 캠페인으로 인지도가 올랐다. 로고와 색을 바꾼 과정을 정리했다.\n"


class MarketingClaude:
    def __init__(self):
        self.calls = 0

    def run(self, args, *, timeout, memory_limit_bytes=None, env=None, cwd=None, stdin=None):
        assert args[0] == "claude" and "ANTHROPIC_API_KEY" not in (env or {})
        props = json.loads(args[args.index("--json-schema") + 1])["properties"]
        self.calls += 1
        if "actions" in props:
            data = {"actions": []}
        else:
            data = {"title": "브랜드 리뉴얼 사례", "summary": "리뉴얼 캠페인 기록이다.", "keywords": ["브랜드"],
                    "category_id": None, "new_category_path": ["마케팅", "브랜딩 사례"],
                    "new_category_description": "브랜딩 사례 모음", "reason": "브랜드 사례라서"}
        envelope = {"type": "result", "subtype": "success", "is_error": False, "duration_ms": 5,
                    "structured_output": data, "usage": {"input_tokens": 10, "output_tokens": 5}}
        return ProcessResult(0, json.dumps(envelope, ensure_ascii=False).encode(), b"")


def test_delete_a_category_branch_end_to_end(own_db_url, tmp_path, monkeypatch):
    url = own_db_url
    monkeypatch.setenv("GA_EMBEDDER", "fake")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "e2e-fake-token-not-real")
    monkeypatch.setattr(search_ai, "SubprocessRunner", lambda: MarketingClaude())
    with psycopg.connect(url) as c:
        ensure_owner(c, "owner")
    env = {"DATABASE_URL": url, "ORIGINALS_DIR": str(tmp_path / "orig"), "MODELS_DIR": str(tmp_path / "m"),
           "CLAUDE_CODE_OAUTH_TOKEN": "e2e-fake-token-not-real"}
    container = build_container(load_settings(env))
    client = TestClient(create_app(container), base_url="http://127.0.0.1:8000")
    worker = build_worker(container.settings, container)
    worker.scheduler.run_due()

    def drain(lane):
        while worker.lanes[lane].run_once():
            pass

    r = client.post("/api/documents/files", files=[("files", ("brand.md", BODY.encode(), "text/markdown"))], headers=POST)
    doc = r.json()["items"][0]["document"]["id"]
    drain(0)
    drain(1)

    def cats():
        return {c["name"]: c for c in client.get("/api/categories", headers=GET).json()["items"]}

    before = cats()
    mkt, sub, unc = before["마케팅"]["id"], before["브랜딩 사례"]["id"], before["미분류"]["id"]
    assert before["브랜딩 사례"]["parent_id"] == mkt and before["브랜딩 사례"]["document_count"] == 1

    # 살아 있는 자료가 있으면 위에서도 아래에서도 못 지운다
    for target in (mkt, sub):
        r = client.delete(f"/api/categories/{target}", headers=POST)
        assert r.status_code == 409
        assert r.json()["error"] == {"code": "category.not_empty", "detail": {"document_count": 1}}
    r = client.delete(f"/api/categories/{unc}", headers=POST)
    assert r.status_code == 409 and r.json()["error"]["code"] == "category.protected"
    r = client.delete("/api/categories/999999", headers=POST)
    assert r.status_code == 404 and r.json()["error"]["code"] == "category.not_found"
    assert set(cats()) == {"마케팅", "브랜딩 사례", "미분류"}

    # 자료를 휴지통으로 보내면 지울 수 있다
    assert client.delete(f"/api/documents/{doc}", headers=POST).status_code == 204
    r = client.delete(f"/api/categories/{mkt}", headers=POST)
    assert r.status_code == 204 and r.content == b""

    # 목록, 은하, 나무에서 사라진다
    assert set(cats()) == {"미분류"}
    galaxy = client.get("/api/galaxy", headers=GET).json()
    assert {c["id"] for c in galaxy["categories"]}.isdisjoint({mkt, sub})
    tree = client.get("/api/yggdrasil/tree", headers=GET).json()
    assert doc not in [d["document"]["id"] for b in tree["branches"] for d in b["documents"]]
    assert all(b["category"]["id"] not in (mkt, sub) for b in tree["branches"])
    with psycopg.connect(url) as c:
        rows = c.execute("SELECT id FROM categories WHERE deleted_at IS NOT NULL ORDER BY id").fetchall()
        audit = c.execute("SELECT actor_kind, actor_login_id, target_type, target_id, target_title, detail "
                          "FROM audit_log WHERE action = 'category.deleted'").fetchall()
        assert c.execute("SELECT category_id FROM documents WHERE id = %s", (doc,)).fetchone()[0] == sub
    assert [r[0] for r in rows] == [mkt, sub]
    assert audit == [("user", "owner", "category", mkt, "마케팅", {"path": ["마케팅"], "descendant_count": 1})]

    # 이미 지운 것은 404
    r = client.delete(f"/api/categories/{sub}", headers=POST)
    assert r.status_code == 404 and r.json()["error"]["code"] == "category.not_found"

    # 휴지통의 자료를 되살리면 지운 묶음의 맨 위가 없으니 미분류로 간다
    r = client.post(f"/api/trash/{doc}/restore", headers=POST)
    assert r.status_code == 200
    body = r.json()
    assert body["category"]["id"] == unc
    assert body["restore_detail"] == {"category_changed": True, "reason": "uncategorized", "original_category_id": sub}
    assert cats()["미분류"]["document_count"] == 1
    tree = client.get("/api/yggdrasil/tree", headers=GET).json()
    assert [d["document"]["category_path"] for b in tree["branches"] for d in b["documents"]] == [["미분류"]]
