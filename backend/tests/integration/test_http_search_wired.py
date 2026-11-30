"""조립된 api(진짜 조립 상자 + PostgreSQL)로 검색·답변 요청·작업 보기를 부른다."""
from datetime import UTC, datetime

import psycopg
from fastapi.testclient import TestClient

from app.adapters.inbound.http.app import create_app
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings
from tests.integration.fresh_db import own_db_url  # noqa: F401  (모듈 전용 시험용 데이터베이스)
from tests.eval.seed import insert_document

HOST = {"host": "127.0.0.1:8000"}
POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}


def test_search_answer_and_job_through_the_wired_app(own_db_url, monkeypatch):
    monkeypatch.setenv("GA_EMBEDDER", "fake")  # 진짜 모델을 내려받지 않는다
    with psycopg.connect(own_db_url) as c:
        d, _ = insert_document(c, "조립 확인용 고유문서", "# 장\n\n쏼라쏼라 고유한 낱말이 들어 있는 본문", summary="요약")
        c.execute("DELETE FROM app_settings WHERE key = 'ai.token_present'")
        c.commit()
    container = build_container(load_settings({"DATABASE_URL": own_db_url}))
    client = TestClient(create_app(container), base_url="http://127.0.0.1:8000")

    r = client.get("/api/search", params={"q": "쏼라쏼라의"}, headers=HOST)
    assert r.status_code == 200
    body = r.json()
    assert body["semantic_available"] is True  # 조립된 embedder(가짜)를 검색이 쓴다
    assert body["results"][0]["document"]["id"] == d and body["results"][0]["excerpt_from"] == "body"
    assert body["results"][0]["document"]["category"]["name"] == "미분류"

    r = client.post("/api/answers", json={"question": "쏼라쏼라?"}, headers=POST)
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai.unavailable"

    with psycopg.connect(own_db_url) as c:
        c.execute("INSERT INTO app_settings (key, value) VALUES ('ai.token_present', 'true')"
                  " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value")
        c.commit()
    r = client.post("/api/answers", json={"question": "쏼라쏼라?"}, headers=POST)
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    with psycopg.connect(own_db_url) as c:
        row = c.execute("SELECT kind, lane, priority, status FROM jobs WHERE id = %s", (job_id,)).fetchone()
    assert row == ("answer", "ai", 100, "queued")
    job = client.get(f"/api/jobs/{job_id}", headers=HOST).json()
    assert job == {"id": job_id, "kind": "answer", "status": "queued", "error_code": None, "result": None}
    assert client.get("/api/jobs/999999999", headers=HOST).status_code == 404
