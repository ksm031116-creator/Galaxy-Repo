"""HTTP: GET /api/search, POST /api/answers, GET /api/jobs/{id} (docs/API_CONTRACT.md "검색과 AI 답변")."""
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.adapters.inbound.http import search as search_http
from app.adapters.inbound.http.app import create_app
from app.application.audit.writer import Actor
from app.application.documents.views import summary_view
from app.application.ports.search_index import SearchFilters
from app.application.search.answers import AiUnavailable, InvalidQuestion
from app.application.search.search_documents import SearchHit, SearchOutcome
from app.bootstrap.container import Container
from app.bootstrap.settings import load_settings

HOST = {"host": "127.0.0.1:8000"}
POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}
T = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def row(**over):
    base = dict(id=12, kind="file", title="brand_cases", original_name="brand_cases.pdf", mime="application/pdf",
                size_bytes=482133, status="done", status_detail=None, summary="요약", keywords=["브랜드"],
                partial_summary=False,
                category={"id": 3, "name": "브랜드", "color_index": 2, "path": [{"id": 3, "name": "브랜드"}]},
                uploader={"id": 1, "login_id": "owner"}, created_at=T, updated_at=T, deleted_at=None)
    base.update(over)
    return base


class FakeSearch:
    def __init__(self):
        self.calls = []

    def search(self, query, limit=20, filters=None):
        self.calls.append((query, limit, filters))
        hit = SearchHit(summary_view(row()), 0.83, "일치한 부분", "body", "2장 > 사례")
        return SearchOutcome(query, False, [hit])


class FakeRequest:
    def __init__(self, error=None):
        self.error = error
        self.questions = []

    def run(self, question, actor=None):
        self.questions.append(question)
        if self.error:
            raise self.error
        return 90


class FakeGetJob:
    def run(self, job_id):
        if job_id != 90:
            return None
        return {"id": 90, "kind": "answer", "status": "done", "error_code": None,
                "result": {"found": False, "answer": "", "citations": []}}


def client(request=None, search=None):
    c = Container(load_settings({}))
    c.provide("search.documents", search or FakeSearch())
    c.provide("search.request_answer", request or FakeRequest())
    c.provide("search.get_job", FakeGetJob())
    c.provide("current_actor", lambda: Actor(kind="user", account_id=1, login_id="owner", role="owner"))
    return TestClient(create_app(c, [search_http]), base_url="http://127.0.0.1:8000")


def test_search_returns_contract_shape():
    s = FakeSearch()
    r = client(search=s).get("/api/search", params={"q": "지난번 브랜드 사례"}, headers=HOST)
    assert r.status_code == 200
    body = r.json()
    assert body["query"] == "지난번 브랜드 사례" and body["semantic_available"] is False
    res = body["results"][0]
    assert res["score"] == 0.83 and res["excerpt"] == "일치한 부분" and res["excerpt_from"] == "body"
    assert res["heading_path"] == "2장 > 사례"
    doc = res["document"]
    assert doc == {
        "id": 12, "kind": "file", "title": "brand_cases", "original_name": "brand_cases.pdf",
        "mime": "application/pdf", "size_bytes": 482133, "status": "done", "status_detail": None,
        "summary": "요약", "keywords": ["브랜드"], "partial_summary": False,
        "category": {"id": 3, "name": "브랜드", "color_index": 2, "path": [{"id": 3, "name": "브랜드"}]},
        "uploaded_by": {"id": 1, "login_id": "owner"},
        "created_at": "2026-11-30T12:00:00Z", "updated_at": "2026-11-30T12:00:00Z", "deleted_at": None,
    }
    assert s.calls == [("지난번 브랜드 사례", 20, SearchFilters())]


def test_search_passes_filters_and_clamps_limit():
    s = FakeSearch()
    client(search=s).get("/api/search", params={"q": "x", "limit": 999, "category_id": 3, "kind": "url"}, headers=HOST)
    assert s.calls[0] == ("x", 50, SearchFilters(category_id=3, kind="url"))


def test_search_rejects_missing_query_and_bad_kind():
    c = client()
    for params in ({}, {"q": "  "}, {"q": "x", "kind": "video"}, {"q": "x", "limit": "abc"},
                   {"q": "x", "category_id": "z"}):
        r = c.get("/api/search", params=params, headers=HOST)
        assert r.status_code == 400 and r.json() == {"error": {"code": "search.invalid", "detail": {}}}


def test_answer_request_is_202_with_job_id():
    req = FakeRequest()
    r = client(request=req).post("/api/answers", json={"question": "브랜드 사례?"}, headers=POST)
    assert r.status_code == 202 and r.json() == {"job_id": 90} and req.questions == ["브랜드 사례?"]


def test_answer_request_without_ai_is_503():
    r = client(request=FakeRequest(AiUnavailable())).post("/api/answers", json={"question": "q"}, headers=POST)
    assert r.status_code == 503 and r.json() == {"error": {"code": "ai.unavailable", "detail": {}}}


def test_answer_request_with_bad_body_is_400():
    c = client(request=FakeRequest(InvalidQuestion()))
    assert c.post("/api/answers", json={"question": ""}, headers=POST).json()["error"]["code"] == "question.invalid"
    r = c.post("/api/answers", content=b"not json", headers=POST)
    assert r.status_code == 400 and r.json()["error"]["code"] == "question.invalid"


def test_answer_request_needs_the_guard_header():
    no_header = {k: v for k, v in POST.items() if k != "x-requested-with"}
    assert client().post("/api/answers", json={"question": "q"}, headers=no_header).status_code == 403


def test_get_job_and_404():
    c = client()
    r = c.get("/api/jobs/90", headers=HOST)
    assert r.status_code == 200 and r.json()["result"] == {"found": False, "answer": "", "citations": []}
    r = c.get("/api/jobs/1", headers=HOST)
    assert r.status_code == 404 and r.json() == {"error": {"code": "job.not_found", "detail": {}}}
