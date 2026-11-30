"""처음부터 끝까지: 진짜 FastAPI 앱 + 진짜 worker 처리기 + PostgreSQL + 가짜 Embedder + 대본대로 답하는 가짜 `claude`.

올리기 -> 변환 줄(변환·색인) -> AI 줄(정리) -> reindex(meta) -> 검색 -> 보기 -> 은하 -> AI 답변
-> 다시 배치 -> 제목 직접 수정 후 다시 정리(덮어쓰지 않음) -> 삭제(검색·은하에서 사라짐).
토큰이 없을 때의 흐름도 따로 본다. 진짜 Claude는 부르지 않는다.
"""
import json
import re

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.http.app import create_app
from app.adapters.inbound.worker.main import build_worker
from app.adapters.outbound.postgres.owner import ensure_owner
from app.application.ports.ingest import ProcessResult
from app.bootstrap.container import build_container
from app.bootstrap.features import search_ai
from app.bootstrap.settings import load_settings
from app.domain.citations import normalize_for_match
from tests.integration.fresh_db import own_db_url  # noqa: F401

GET = {"host": "127.0.0.1:8000"}
POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}
SUMMARY_WORD = "별똥별관측요약"
BODY = (
    "# 탐사 기록\n\n화성 궤도에서 측정한 먼지 폭풍 자료를 정리했다. 폭풍은 사흘 동안 이어졌고 태양광 패널 출력이 절반으로 줄었다.\n\n"
    "## 장비\n\n분광기와 열화상 카메라를 함께 썼다.\n"
)


class ScriptedClaude:
    """ProcessRunner 자리에 들어가는 가짜 `claude`. 답의 틀(--json-schema)을 보고 정해 둔 답을 돌려준다."""

    def __init__(self):
        self.calls = []
        self.titles = ["화성 먼지 폭풍 탐사", "AI가 다시 지은 제목"]

    def run(self, args, *, timeout, memory_limit_bytes=None, env=None, cwd=None, stdin=None):
        assert args[0] == "claude" and "--bare" not in args and "ANTHROPIC_API_KEY" not in (env or {})
        props = json.loads(args[args.index("--json-schema") + 1])["properties"]
        text = stdin.decode("utf-8")
        self.calls.append({"kind": next(iter(props)), "timeout": timeout, "stdin": text})
        if "found" in props:
            data = self._answer(text)
        elif "actions" in props:
            data = {"actions": []}
        else:
            data = {
                "title": self.titles.pop(0) if self.titles else "또 다른 제목",
                "summary": f"화성 먼지 폭풍을 관측한 기록이다.\n{SUMMARY_WORD} 메모를 남겼다.",
                "keywords": ["화성", "먼지 폭풍"], "category_id": None, "new_category_path": ["천문학"],
                "new_category_description": "우주와 천체 관측", "reason": "행성 관측 기록이라 천문학",
            }
        envelope = {"type": "result", "subtype": "success", "is_error": False, "duration_ms": 12,
                    "structured_output": data, "usage": {"input_tokens": 321, "output_tokens": 45}}
        return ProcessResult(0, json.dumps(envelope, ensure_ascii=False).encode(), b"")

    @staticmethod
    def _answer(text):
        m = re.search(r"PASSAGES:\n<<<DATA (\w+)>>>\n(.*?)\n<<<END DATA \1>>>", text, re.DOTALL)
        passages = json.loads(m.group(2))
        first = passages[0]
        return {"found": True, "answer": "먼지 폭풍은 사흘 동안 이어졌습니다.",
                "citations": [{"chunk_id": first["chunk_id"], "quote": first["text"][:30]}]}


def make_system(url, tmp_path, monkeypatch, token: bool):
    monkeypatch.setenv("GA_EMBEDDER", "fake")
    if token:
        monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "e2e-fake-token-not-real")
    else:
        monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    claude = ScriptedClaude()
    monkeypatch.setattr(search_ai, "SubprocessRunner", lambda: claude)
    with psycopg.connect(url) as c:
        ensure_owner(c, "owner")
    env = {"DATABASE_URL": url, "ORIGINALS_DIR": str(tmp_path / "orig"), "MODELS_DIR": str(tmp_path / "m")}
    if token:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = "e2e-fake-token-not-real"
    container = build_container(load_settings(env))
    client = TestClient(create_app(container), base_url="http://127.0.0.1:8000")
    worker = build_worker(container.settings, container)

    def drain(lane):
        n = 0
        while worker.lanes[lane].run_once():
            n += 1
        return n

    return client, worker, claude, drain


def q(url, sql, *params):
    with psycopg.connect(url) as c:
        return c.execute(sql, params).fetchall()


def upload(client, name, data):
    r = client.post("/api/documents/files", files=[("files", (name, data, "text/markdown"))], headers=POST)
    assert r.status_code == 200, r.text
    return r.json()["items"][0]["document"]["id"]


def search_ids(client, query):
    r = client.get("/api/search", params={"q": query}, headers=GET)
    assert r.status_code == 200, r.text
    return [x["document"]["id"] for x in r.json()["results"]], r.json()


def test_whole_flow_with_a_scripted_claude(own_db_url, tmp_path, monkeypatch):
    url = own_db_url
    client, worker, claude, drain = make_system(url, tmp_path, monkeypatch, token=True)
    worker.scheduler.run_due()  # worker가 토큰 있음을 알린다(ai.token_present)
    assert client.get("/api/status", headers=GET).json()["ai"] == {"available": True, "reason": None}

    doc = upload(client, "mars_dust.md", BODY.encode())
    assert drain(0) >= 1  # 변환 줄: 변환 + 색인
    assert q(url, "SELECT status FROM documents WHERE id = %s", doc)[0][0] == "analyzing"
    assert drain(1) == 1  # AI 줄: 정리
    assert claude.calls[0]["kind"] == "title" and claude.calls[0]["timeout"] == 120
    assert "<<<DATA " in claude.calls[0]["stdin"] and "먼지 폭풍" in claude.calls[0]["stdin"]

    title, summary, status, keywords, cat_id = q(
        url, "SELECT title, summary, status, keywords, category_id FROM documents WHERE id = %s", doc)[0]
    assert title == "화성 먼지 폭풍 탐사" and SUMMARY_WORD in summary and status == "done"
    assert keywords == ["화성", "먼지 폭풍"]
    name, is_new, color = q(url, "SELECT name, is_new, color_index FROM categories WHERE id = %s", cat_id)[0]
    assert name == "천문학" and is_new and 0 <= color <= 9
    assert q(url, "SELECT count(*) FROM star_positions WHERE document_id = %s", doc)[0][0] == 1
    actions = {a for (a,) in q(url, "SELECT action FROM audit_log")}
    assert {"document.created", "document.analyzed", "category.created"} <= actions
    assert q(url, "SELECT actor_kind, on_behalf_of FROM audit_log WHERE action = 'document.analyzed'")[0] == (
        "ai", "owner")
    assert q(url, "SELECT count(*) FROM change_sets WHERE kind = 'analyze'")[0][0] == 1
    assert q(url, "SELECT purpose, input_tokens, output_tokens, estimated FROM ai_usage")[0] == (
        "analyze", 321, 45, False)

    # reindex(meta)가 돌면 요약에만 있는 낱말로 찾힌다
    assert search_ids(client, SUMMARY_WORD)[0] == []
    assert drain(0) >= 1
    ids, body = search_ids(client, SUMMARY_WORD)
    assert ids == [doc] and body["results"][0]["excerpt_from"] == "meta"
    assert body["semantic_available"] is True
    # 제목(heading)에만 있는 낱말도 찾힌다
    assert search_ids(client, "장비")[0][:1] == [doc]

    detail = client.get(f"/api/documents/{doc}", headers=GET).json()
    assert detail["category"]["path"] == [{"id": cat_id, "name": "천문학"}]
    assert body["results"][0]["document"]["category"] == detail["category"]  # 검색과 목록이 같은 모양
    galaxy = client.get("/api/galaxy", headers=GET).json()
    star = next(s for s in galaxy["stars"] if s["document_id"] == doc)
    assert star["pending"] is False and star["category_id"] == cat_id

    # AI 답변: 맨 앞 우선순위 -> 처리 -> 원문에 있는 인용
    r = client.post("/api/answers", json={"question": "먼지 폭풍은 며칠 동안 이어졌나"}, headers=POST)
    assert r.status_code == 202
    job = r.json()["job_id"]
    assert drain(1) == 1 and claude.calls[-1]["timeout"] == 45
    view = client.get(f"/api/jobs/{job}", headers=GET).json()
    assert view["status"] == "done" and view["result"]["found"] is True
    cite = view["result"]["citations"][0]
    assert cite["document_id"] == doc and cite["title"] == "화성 먼지 폭풍 탐사"
    assert normalize_for_match(cite["quote"]) in normalize_for_match(BODY)

    # 다시 배치
    r = client.post("/api/galaxy/relayout", headers=POST)
    assert r.status_code == 202
    relayout_job = r.json()["job_id"]
    drain(0)
    assert client.get(f"/api/jobs/{relayout_job}", headers=GET).json()["status"] == "done"
    assert client.get("/api/galaxy", headers=GET).json()["layout_version"] == 2

    # 사람이 제목을 고치면 다시 정리해도 덮어쓰지 않는다
    rv = client.get(f"/api/documents/{doc}", headers=GET).json()["row_version"]
    r = client.patch(f"/api/documents/{doc}", json={"row_version": rv, "title": "내가 고친 제목"}, headers=POST)
    assert r.status_code == 200 and r.json()["locks"]["title"] is True
    drain(0)
    r = client.post(f"/api/documents/{doc}/reanalyze", headers=POST)
    assert r.status_code == 202
    assert drain(1) == 1
    after = client.get(f"/api/documents/{doc}", headers=GET).json()
    assert after["title"] == "내가 고친 제목" and after["status"] == "done"
    assert claude.titles == []  # 두 번째 정리도 실제로 돌았다

    # 지우면 검색과 은하에서 사라진다
    assert client.delete(f"/api/documents/{doc}", headers=POST).status_code == 204
    assert search_ids(client, SUMMARY_WORD)[0] == []
    assert doc not in [s["document_id"] for s in client.get("/api/galaxy", headers=GET).json()["stars"]]


def test_without_a_token_documents_wait_and_search_still_works(own_db_url, tmp_path, monkeypatch):
    url = own_db_url
    client, worker, claude, drain = make_system(url, tmp_path, monkeypatch, token=False)
    assert worker.ai_enabled is False
    worker.scheduler.run_due()
    doc = upload(client, "nebula.md", "# 성운지도\n\n오리온자리 근처의 가스 구름을 그렸다.\n".encode())
    drain(0)
    status, detail = q(url, "SELECT status, status_detail FROM documents WHERE id = %s", doc)[0]
    assert (status, detail) == ("waiting_ai", "ai.no_token")
    # AI 정리 전에도 제목(heading)에만 있는 낱말로 찾힌다
    assert search_ids(client, "성운지도")[0][:1] == [doc]
    r = client.post("/api/answers", json={"question": "성운"}, headers=POST)
    assert r.status_code == 503 and r.json() == {"error": {"code": "ai.unavailable", "detail": {}}}
    assert client.get("/api/status", headers=GET).json()["ai"] == {"available": False, "reason": "ai.no_token"}
    assert claude.calls == []
    galaxy = client.get("/api/galaxy", headers=GET).json()
    assert next(s for s in galaxy["stars"] if s["document_id"] == doc)["pending"] is True


@pytest.fixture(autouse=True)
def _isolate_db(own_db_url):
    """두 시험이 같은 모듈 시험용 데이터베이스를 쓰므로 시작 전에 자료와 작업, 설정을 비운다."""
    with psycopg.connect(own_db_url) as c:
        c.execute("DELETE FROM documents")
        c.execute("DELETE FROM jobs")
        c.execute("DELETE FROM app_settings")
        c.commit()
