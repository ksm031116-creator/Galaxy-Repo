"""서버와 화면의 약속이 어긋나지 않게 하는 시험.

진짜 FastAPI 앱 + PostgreSQL + 가짜 Embedder + 대본대로 답하는 가짜 `claude` 로 현실적인 순서를 한 번 돌고,
엔드포인트마다 응답을 `frontend/tests/fixtures/server/*.json` 으로 남긴다. 화면 시험(frontend/tests/server-fixtures.test.tsx)이
같은 파일을 읽어 진짜 클라이언트와 화면에 먹인다.

- 평소(`scripts/test.sh integration`): 파일을 쓰지 않는다. 대신 지금 서버의 응답 "모양"(키와 값의 종류)을
  커밋된 파일과 견줘서, 서버가 몰래 바뀌면 여기서 실패한다.
- 다시 만들기(`scripts/test.sh record-fixtures`): GA_RECORD_FIXTURES 폴더에 파일을 쓴다. 바뀐 파일은 커밋한다.
진짜 Claude 는 부르지 않는다.
"""
import io
import json
import os
import re
import uuid
from collections import deque
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app.adapters.inbound.http.app import create_app
from app.adapters.inbound.worker.main import build_worker
from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.adapters.outbound.postgres.owner import ensure_owner
from app.application.ingest.indexing import Indexer

from app.application.papers.service import PaperFetchService
from app.application.ports.ingest import ProcessResult
from app.bootstrap.container import build_container
from app.bootstrap.features import search_ai
from app.bootstrap.settings import load_settings
from app.domain.paper_records import PaperInfo
from tests.unit.fakes_lane import FakeCatalog, FakeDownloader, FakePageFetcher

FIXTURE_DIR = Path(__file__).resolve().parents[3] / "frontend" / "tests" / "fixtures" / "server"
GET = {"host": "127.0.0.1:8000"}
POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}
ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)$")
STAMP = "2026-12-01T09:00:00Z"

DOCS = {
    "mars.md": ("화성 먼지 폭풍 탐사", ["화성", "먼지 폭풍"], ["천문학"],
                "# 탐사 기록\n\n화성 궤도에서 측정한 먼지 폭풍 자료를 정리했다. 폭풍은 사흘 동안 이어졌고 태양광 패널 출력이 절반으로 줄었다.\n\n## 장비\n\n분광기와 열화상 카메라를 함께 썼다.\n"),
    "bread.md": ("통밀빵 굽는 법", ["빵", "발효"], ["요리", "제빵"],
                "# 통밀빵\n\n통밀가루와 물, 소금, 이스트를 섞어 반죽한다. 한 시간 발효한 뒤 이백 도 오븐에서 삼십 분 굽는다.\n"),
    "deadlock.md": ("교착 상태와 해결", ["교착 상태", "운영체제"], ["컴퓨터", "운영체제"],
                    "# 교착 상태\n\n둘 이상의 프로세스가 서로 상대가 가진 자원을 기다리며 멈추는 현상이다. 자원 순서를 정하면 예방할 수 있다.\n"),
}
ARXIV = PaperInfo(title="Interstellar Dust Survey", authors=("Alice Kim", "Bob Lee"), year=2024, venue="arXiv",
                  doi="10.1000/dust", arxiv_id="2401.00001", landing_url="https://arxiv.org/abs/2401.00001",
                  pdf_url="https://arxiv.org/pdf/2401.00001", open_access=True, source="arxiv")
CLOSED = PaperInfo(title="Closed Journal Paper", authors=("Zed",), year=2020, doi="10.1000/closed", source="openalex")


def make_pdf() -> bytes:
    import pymupdf
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_textbox(pymupdf.Rect(60, 60, 540, 780),
                        "Interstellar dust survey. We measured dust grains between the stars and found size peaks. " * 12)
    return pdf.tobytes()


class Script:
    """ProcessRunner 자리에 들어가는 가짜 `claude`. 정리 요청은 올린 순서대로 정해 둔 결과를 준다."""

    def __init__(self):
        self.queue = deque((t, k, p) for (t, k, p, _body) in DOCS.values())
        self.last = ("다시 정리한 제목", ["키워드"], ["천문학"])

    def run(self, args, *, timeout, memory_limit_bytes=None, env=None, cwd=None, stdin=None):
        props = json.loads(args[args.index("--json-schema") + 1])["properties"]
        text = stdin.decode("utf-8")
        if "found" in props:
            m = re.search(r"PASSAGES:\n<<<DATA (\w+)>>>\n(.*?)\n<<<END DATA \1>>>", text, re.DOTALL)
            first = json.loads(m.group(2))[0]
            data = {"found": True, "answer": "먼지 폭풍은 사흘 동안 이어졌습니다.",
                    "citations": [{"chunk_id": first["chunk_id"], "quote": first["text"][:30]}]}
        elif "actions" in props:
            data = {"actions": []}
        else:
            self.last = self.queue.popleft() if self.queue else self.last
            title, keywords, path = self.last
            data = {"title": title, "summary": f"{title}에 대한 요약이다.\n핵심만 짧게 적었다.", "keywords": keywords,
                    "category_id": None, "new_category_path": path, "new_category_description": f"{path[-1]} 자료",
                    "reason": f"{path[-1]} 내용이라 분류"}
        envelope = {"type": "result", "subtype": "success", "is_error": False, "duration_ms": 12,
                    "structured_output": data, "usage": {"input_tokens": 321, "output_tokens": 45}}
        return ProcessResult(0, json.dumps(envelope, ensure_ascii=False).encode(), b"")


def normalize(value):
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize(v) for v in value]
    if isinstance(value, str) and ISO.match(value):
        return STAMP
    if isinstance(value, float):
        return round(value, 3)
    return value


def signature(value):
    """값은 버리고 모양만 남긴다. null 은 무엇과도 맞는다(없을 수도 있는 값이라서)."""
    if isinstance(value, dict):
        return {k: signature(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [signature(value[0])] if value else []
    if value is None:
        return None
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    return "string"


def shape_problems(path, recorded, fresh):
    if recorded is None or fresh is None:
        return []
    if isinstance(recorded, dict) and isinstance(fresh, dict):
        out = []
        for k in sorted(set(recorded) | set(fresh)):
            if k not in recorded:
                out.append(f"{path}.{k}: 서버가 새로 내놓는 항목(저장된 파일에 없음)")
            elif k not in fresh:
                out.append(f"{path}.{k}: 저장된 파일에는 있는데 서버가 더는 내놓지 않음")
            else:
                out += shape_problems(f"{path}.{k}", recorded[k], fresh[k])
        return out
    if isinstance(recorded, list) and isinstance(fresh, list):
        return shape_problems(path + "[]", recorded[0], fresh[0]) if recorded and fresh else []
    if recorded != fresh:
        return [f"{path}: 값의 종류가 {recorded} -> {fresh} 로 바뀜"]
    return []


class Recorder:
    def __init__(self, index_name="_index"):
        self.index_name = index_name
        self.bodies: dict[str, object] = {}
        self.index: dict[str, dict] = {}

    def put(self, name, response, *, expect=None):
        if expect is not None:
            assert response.status_code == expect, f"{name}: {response.status_code} {response.text}"
        req = response.request
        path = req.url.path + (("?" + req.url.query.decode()) if req.url.query else "")
        self.index[name] = {"method": req.method, "path": path, "status": response.status_code}
        if response.status_code != 204 and "application/json" in response.headers.get("content-type", ""):
            self.bodies[name] = normalize(response.json())
        return response

    def finish(self):
        files = {f"{n}.json": b for n, b in self.bodies.items()}
        files[self.index_name + ".json"] = dict(sorted(self.index.items()))
        out = os.environ.get("GA_RECORD_FIXTURES")
        if out:
            folder = Path(out)
            folder.mkdir(parents=True, exist_ok=True)
            for name, body in files.items():
                (folder / name).write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return
        if not FIXTURE_DIR.is_dir():
            pytest.skip("frontend/tests/fixtures/server 가 없다(처음이면 scripts/test.sh record-fixtures)")
        problems = []
        stored = {p.name for p in FIXTURE_DIR.glob("*.json")}
        for name in sorted(set(files) - stored):
            problems.append(f"{name}: 저장된 파일이 없다")
        for name, body in files.items():
            path = FIXTURE_DIR / name
            if not path.is_file():
                continue
            recorded = json.loads(path.read_text(encoding="utf-8"))
            if name == self.index_name + ".json":
                for k in sorted(set(recorded) ^ set(body)):
                    problems.append(f"_index.{k}: 엔드포인트 목록이 달라짐")
                for k in set(recorded) & set(body):
                    if recorded[k]["status"] != body[k]["status"]:
                        problems.append(f"_index.{k}: HTTP 상태 {recorded[k]['status']} -> {body[k]['status']}")
                continue
            problems += shape_problems(name, signature(recorded), signature(body))
        assert not problems, ("서버 응답이 저장된 약속과 다르다. 의도한 변경이면 docs/API_CONTRACT.md 와 화면을 고치고 "
                              "scripts/test.sh record-fixtures 로 다시 만든다:\n" + "\n".join(problems))


def make_db(prefix):
    admin = os.environ.get("TEST_ADMIN_DATABASE_URL")
    if not admin:
        pytest.skip("TEST_ADMIN_DATABASE_URL is not set (run: scripts/test.sh integration)")
    name = prefix + uuid.uuid4().hex[:10]
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.rsplit("/", 1)[0] + "/" + name
    upgrade_to_head(url)
    return admin, name, url


def drop_db(admin, name):
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.fixture
def owner_db():
    admin, name, url = make_db("test_ct_")
    yield url
    drop_db(admin, name)


@pytest.fixture
def accounts_db():
    admin, name, url = make_db("test_cta_")
    yield url
    drop_db(admin, name)


def build_system(url, tmp_path, monkeypatch, *, mode="single_owner", papers=False):
    monkeypatch.setenv("GA_EMBEDDER", "fake")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "contract-fake-token-not-real")
    monkeypatch.setenv("GA_AUTH_MODE", mode)
    monkeypatch.setenv("BACKUPS_DIR", str(tmp_path / "backups"))
    script = Script()
    monkeypatch.setattr(search_ai, "SubprocessRunner", lambda: script)
    with psycopg.connect(url) as c:
        ensure_owner(c, "owner")
    env = {"DATABASE_URL": url, "ORIGINALS_DIR": str(tmp_path / "orig"), "MODELS_DIR": str(tmp_path / "m"),
           "CLAUDE_CODE_OAUTH_TOKEN": "contract-fake-token-not-real"}
    container = build_container(load_settings(env))
    if papers:
        container.replace("paper_fetch_service", PaperFetchService(
            container.uow, container.get("blob_store"),
            FakeCatalog(arxiv=ARXIV, openalex=CLOSED), FakeDownloader({ARXIV.pdf_url: make_pdf()}), FakePageFetcher(),
            Indexer(container.uow, container.get("embedder")), ai_available=True))
    worker = build_worker(container.settings, container)

    def drain(lane):
        n = 0
        while worker.lanes[lane].run_once():
            n += 1
        return n

    return container, worker, drain


def client_for(container):
    return TestClient(create_app(container), base_url="http://127.0.0.1:8000")


def sql_run(url, query, *params):
    with psycopg.connect(url) as c:
        rows = c.execute(query, params).fetchall() if query.lstrip().upper().startswith("SELECT") else (c.execute(query, params), None)[1]
        c.commit()
        return rows


def upload(rec, client, name, data, label):
    r = client.post("/api/documents/files", files=[("files", (name, data, "text/markdown"))], headers=POST)
    rec.put(label, r, expect=200)
    return r.json()["items"][0]


CODE_V1 = "def greet(name):\n    return 'hi ' + name\n\n\nprint(greet('a'))\n".encode()
CODE_V2 = "def greet(name):\n    return 'hi ' + name\n\n\nprint(greet('b'))\nprint('end')\n".encode()


def settle(drain):
    """변환 줄과 AI 줄이 더 할 일이 없을 때까지 번갈아 돈다."""
    for _ in range(10):
        if drain(0) + drain(1) == 0:
            return


def test_single_owner_sequence(owner_db, tmp_path, monkeypatch):
    url = owner_db
    container, worker, drain = build_system(url, tmp_path, monkeypatch, papers=True)
    client = client_for(container)
    rec = Recorder()

    rec.put("health", client.get("/api/health", headers=GET), expect=200)
    rec.put("session", client.get("/api/session", headers=GET), expect=200)
    rec.put("status_no_token", client.get("/api/status", headers=GET), expect=200)
    worker.scheduler.run_due()
    rec.put("status", client.get("/api/status", headers=GET), expect=200)

    # 올리기: 문서 셋 + 빈 파일(거절) + 같은 파일 다시(중복) + 메모 + 주소
    ids = {}
    for name, (_t, _k, _p, body) in DOCS.items():
        item = upload(rec, client, name, body.encode(), "upload_" + name.split(".")[0])
        assert item["result"] == "created"
        ids[name] = item["document"]["id"]
    assert upload(rec, client, "empty.md", b"", "upload_rejected")["result"] == "rejected"
    assert upload(rec, client, "mars.md", DOCS["mars.md"][3].encode(), "upload_duplicate")["result"] == "duplicate"
    rec.put("galaxy_pending", client.get("/api/galaxy", headers=GET), expect=200)
    rec.put("documents_processing", client.get("/api/documents", headers=GET), expect=200)
    memo = client.post("/api/documents/memo", json={"title": "잠깐 메모", "text": "장보기 목록 우유 달걀"}, headers=POST)
    rec.put("memo", memo, expect=201)
    memo_id = memo.json()["document"]["id"]

    drain(0)
    drain(1)
    drain(0)  # reindex(meta)
    mars, bread, deadlock = ids["mars.md"], ids["bread.md"], ids["deadlock.md"]

    rec.put("documents", client.get("/api/documents", headers=GET), expect=200)
    rec.put("documents_page", client.get("/api/documents", params={"limit": 2}, headers=GET), expect=200)
    cats = rec.put("categories", client.get("/api/categories", headers=GET), expect=200).json()["items"]
    rec.put("galaxy", client.get("/api/galaxy", headers=GET), expect=200)
    parent = next(c for c in cats if c["name"] == "요리")
    rec.put("documents_by_category", client.get("/api/documents", params={"category_id": parent["id"]}, headers=GET), expect=200)
    rec.put("documents_with_descendants", client.get(
        "/api/documents", params={"category_id": parent["id"], "include_descendants": "true"}, headers=GET), expect=200)
    rec.put("documents_filtered", client.get("/api/documents", params={"status": "done", "kind": "file"}, headers=GET), expect=200)
    rec.put("search", client.get("/api/search", params={"q": "먼지 폭풍"}, headers=GET), expect=200)
    rec.put("search_category", client.get("/api/search", params={"q": "발효", "limit": 5}, headers=GET), expect=200)
    rec.put("document", client.get(f"/api/documents/{mars}", headers=GET), expect=200)
    rec.put("related", client.get(f"/api/documents/{mars}/related", headers=GET), expect=200)

    # AI 답변
    job = client.post("/api/answers", json={"question": "먼지 폭풍은 며칠 동안 이어졌나"}, headers=POST)
    rec.put("answer_request", job, expect=202)
    drain(1)
    rec.put("job_answer", client.get(f"/api/jobs/{job.json()['job_id']}", headers=GET), expect=200)

    # 변경 묶음
    rec.put("change_sets", client.get("/api/change-sets", headers=GET), expect=200)
    rec.put("audit_ai", client.get("/api/audit", params={"actor": "ai"}, headers=GET), expect=200)

    # 편집 -> 버전 -> 되돌리기
    row = client.get(f"/api/documents/{mars}", headers=GET).json()["row_version"]
    patched = client.patch(f"/api/documents/{mars}", headers=POST, json={
        "row_version": row, "title": "내가 고친 제목", "body_markdown": "# 고친 본문\n\n화성 먼지 폭풍 기록을 다시 썼다. " * 3})
    rec.put("document_patched", patched, expect=200)
    drain(0)
    rec.put("versions", client.get(f"/api/documents/{mars}/versions", headers=GET), expect=200)
    first = client.get(f"/api/documents/{mars}/versions", headers=GET).json()["items"][-1]["version_no"]
    rec.put("version", client.get(f"/api/documents/{mars}/versions/{first}", headers=GET), expect=200)
    rec.put("version_restore", client.post(f"/api/documents/{mars}/versions/{first}/restore", headers=POST), expect=200)
    drain(0)
    # 고친 버전(분류가 천문학)으로 되돌리려는데 그 카테고리가 사라진 경우 -> 알림 코드
    astro = next(c["id"] for c in cats if c["name"] == "천문학")
    versions = client.get(f"/api/documents/{mars}/versions", headers=GET).json()["items"]
    edited = next(v["version_no"] for v in versions if "title" in v["fields"] and v["changed_by"]["kind"] == "user" or v["version_no"] != first)
    sql_run(url, "UPDATE categories SET deleted_at = now() WHERE id = %s", astro)
    rec.put("version_restore_notes", client.post(f"/api/documents/{mars}/versions/{edited}/restore", headers=POST), expect=200)
    drain(0)

    # 휴지통: 카테고리가 사라진 자료의 복구(분류가 바뀐다), 그냥 복구, 완전 삭제
    names = [c["name"] for c in cats]
    # 빵 자료가 실제로 들어 있는 맨 아래 카테고리를 지운다. 여러 단계 카테고리가 생긴 뒤로 빵은 "요리 > 제빵"에 들어가므로
    # 위쪽 "요리"만 지우면 자료의 카테고리는 남아 있어 "분류가 바뀐다" 장면이 되지 않는다.
    leaf = next((c["id"] for c in cats if c["name"] == "제빵"), None)
    assert leaf is not None, names
    sql_run(url, "UPDATE categories SET deleted_at = now() WHERE id = %s", leaf)
    assert client.delete(f"/api/documents/{bread}", headers=POST).status_code == 204
    assert client.delete(f"/api/documents/{deadlock}", headers=POST).status_code == 204
    rec.put("trash", client.get("/api/trash", headers=GET), expect=200)
    rec.put("trash_restore_moved", client.post(f"/api/trash/{bread}/restore", headers=POST), expect=200)
    rec.put("trash_restore", client.post(f"/api/trash/{deadlock}/restore", headers=POST), expect=200)
    assert client.delete(f"/api/documents/{memo_id}", headers=POST).status_code == 204
    rec.put("trash_purge", client.delete(f"/api/trash/{memo_id}", headers=POST), expect=204)
    drain(0)

    # AI 묶음 되돌리기
    sets = client.get("/api/change-sets", headers=GET).json()["items"]
    rec.put("change_set_revert", client.post(f"/api/change-sets/{sets[-1]['id']}/revert", headers=POST), expect=204)
    rec.put("change_sets_reverted", client.get("/api/change-sets", headers=GET), expect=200)
    rec.put("error_change_set_reverted", client.post(f"/api/change-sets/{sets[-1]['id']}/revert", headers=POST), expect=409)
    drain(0)

    # 다시 정리, 다시 시도
    again = client.post(f"/api/documents/{deadlock}/reanalyze", headers=POST)
    rec.put("reanalyze", again, expect=202)
    drain(1)
    rec.put("job_reanalyze", client.get(f"/api/jobs/{again.json()['job_id']}", headers=GET), expect=200)
    rec.put("retry", client.post(f"/api/documents/{deadlock}/retry", headers=POST), expect=202)
    drain(0)
    drain(1)
    drain(0)

    # 논문
    p1 = client.post("/api/papers", json={"url": "https://arxiv.org/abs/2401.00001"}, headers=POST)
    rec.put("paper_created", p1, expect=201)
    p2 = client.post("/api/papers", json={"url": "doi:10.1000/closed"}, headers=POST)
    rec.put("paper_created_closed", p2, expect=201)
    drain(0)
    drain(0)
    drain(1)
    drain(0)
    rec.put("paper_document", client.get(f"/api/documents/{p1.json()['document']['id']}", headers=GET), expect=200)
    rec.put("paper_no_open_access", client.get(f"/api/documents/{p2.json()['document']['id']}", headers=GET), expect=200)
    rec.put("documents_papers", client.get("/api/documents", params={"kind": "paper"}, headers=GET), expect=200)
    rec.put("error_url_invalid", client.post("/api/papers", json={"url": "http://127.0.0.1/x"}, headers=POST), expect=400)

    # 다시 배치, 로그, 백업
    relayout = client.post("/api/galaxy/relayout", headers=POST)
    rec.put("relayout", relayout, expect=202)
    drain(0)
    rec.put("job_relayout", client.get(f"/api/jobs/{relayout.json()['job_id']}", headers=GET), expect=200)
    rec.put("galaxy_relayout", client.get("/api/galaxy", headers=GET), expect=200)
    rec.put("audit", client.get("/api/audit", params={"limit": 200}, headers=GET), expect=200)
    rec.put("audit_page", client.get("/api/audit", params={"limit": 3}, headers=GET), expect=200)
    rec.put("audit_login", client.get("/api/audit", params={"login_id": "owner", "action": "document.updated"}, headers=GET), expect=200)
    rec.put("backups", client.get("/api/admin/backups", headers=GET), expect=200)
    rec.put("status_busy", client.get("/api/status", headers=GET), expect=200)

    # 오류
    rec.put("error_not_found", client.get("/api/documents/99999", headers=GET), expect=404)
    stale = client.patch(f"/api/documents/{mars}", json={"row_version": 1, "title": "x"}, headers=POST)
    rec.put("error_conflict", stale, expect=409)
    rec.put("error_search_invalid", client.get("/api/search", params={"q": ""}, headers=GET), expect=400)
    rec.put("error_memo_empty", client.post("/api/documents/memo", json={"text": " "}, headers=POST), expect=400)
    rec.put("error_missing_header", client.post("/api/documents/memo", json={"text": "a"},
                                                headers={"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000"}), expect=403)
    rec.put("error_version_not_found", client.get(f"/api/documents/{mars}/versions/999", headers=GET), expect=404)
    rec.put("error_cursor_invalid", client.get("/api/documents", params={"cursor": "zzz"}, headers=GET), expect=400)

    # Yggdrasil Diff: 앞 장면의 자료 수·순서가 바뀌지 않도록 흐름 맨 뒤에 둔다
    code = client.post("/api/documents/files", files=[("files", ("greet.py", CODE_V1, "application/octet-stream"))], headers=POST)
    assert code.status_code == 200, code.text
    code_id = code.json()["items"][0]["document"]["id"]
    settle(drain)
    detail = client.get(f"/api/documents/{code_id}", headers=GET).json()
    edited = client.patch(f"/api/documents/{code_id}", headers=POST, json={
        "row_version": detail["row_version"], "title": "인사 함수", "body_markdown": detail["body_markdown"].replace("'hi '", "'hello '")})
    assert edited.status_code == 200, edited.text
    settle(drain)
    rec.put("ygg_revision", client.post(f"/api/documents/{code_id}/revisions", headers=POST, files={"file": ("greet.py", CODE_V2)}), expect=200)
    settle(drain)
    rec.put("ygg_error_revision_unchanged", client.post(f"/api/documents/{code_id}/revisions", headers=POST, files={"file": ("greet.py", CODE_V2)}), expect=409)

    rec.put("ygg_tree", client.get("/api/yggdrasil/tree", headers=GET), expect=200)
    rec.put("ygg_log", client.get("/api/yggdrasil/log", headers=GET), expect=200)
    log = rec.put("ygg_log_document", client.get("/api/yggdrasil/log", params={"document_id": code_id}, headers=GET), expect=200).json()["items"]
    by_action = {}
    for c in reversed(log):  # 오래된 것부터, 같은 종류는 처음 것
        by_action.setdefault(c["action"], c)
    rec.put("ygg_diff_edited", client.get("/api/yggdrasil/diff", params={"document_id": code_id, "to": by_action["edited"]["id"]}, headers=GET), expect=200)
    rec.put("ygg_diff_revision", client.get("/api/yggdrasil/diff", params={"document_id": code_id, "to": by_action["revision_uploaded"]["id"]}, headers=GET), expect=200)
    rec.put("ygg_diff_analyzed", client.get("/api/yggdrasil/diff", params={"document_id": code_id, "to": by_action["analyzed"]["id"]}, headers=GET), expect=200)
    rec.put("ygg_diff_head", client.get("/api/yggdrasil/diff", params={"document_id": code_id, "to": log[0]["id"]}, headers=GET), expect=200)
    rec.put("ygg_storage", client.get("/api/yggdrasil/storage", headers=GET), expect=200)
    overview = rec.put("ygg_overview", client.get("/api/yggdrasil/overview", headers=GET), expect=200).json()
    direct_ids = ",".join(str(c["id"]) for c in overview["categories"])
    rec.put("ygg_tree_direct", client.get("/api/yggdrasil/tree", params={
        "direct_category_ids": direct_ids, "max_per_category": 2}, headers=GET), expect=200)
    rec.put("ygg_error_commit_not_found", client.get("/api/yggdrasil/diff", params={"document_id": code_id, "to": "0000000"}, headers=GET), expect=404)
    rec.finish()


def test_accounts_sequence(accounts_db, tmp_path, monkeypatch):
    url = accounts_db
    container, worker, drain = build_system(url, tmp_path, monkeypatch, mode="accounts")
    owner, member, anon = client_for(container), client_for(container), client_for(container)
    rec = Recorder("_index_accounts")

    rec.put("accounts_session_setup", anon.get("/api/session", headers=GET), expect=200)
    rec.put("accounts_error_required", anon.get("/api/documents", headers=GET), expect=401)
    code = container.get("account_service").announce_setup_code()
    assert code
    rec.put("accounts_error_setup_bad_code", owner.post("/api/setup", json={"setup_code": "XXXX-XXXX", "password": "owner-password-1"}, headers=POST), expect=400)
    rec.put("accounts_setup", owner.post("/api/setup", json={"setup_code": code, "password": "owner-password-1"}, headers=POST), expect=204)
    rec.put("accounts_session_owner", owner.get("/api/session", headers=GET), expect=200)

    rec.put("accounts_register", member.post("/api/auth/register", json={"login_id": "kim", "password": "member-password-1"}, headers=POST), expect=202)
    rec.put("accounts_error_id_taken", anon.post("/api/auth/register", json={"login_id": "kim", "password": "member-password-1"}, headers=POST), expect=409)
    rec.put("accounts_error_login_id_invalid", anon.post("/api/auth/register", json={"login_id": "a b", "password": "member-password-1"}, headers=POST), expect=400)
    rec.put("accounts_error_password_short", anon.post("/api/auth/register", json={"login_id": "lee", "password": "short"}, headers=POST), expect=400)
    rec.put("accounts_error_pending", member.post("/api/auth/login", json={"login_id": "kim", "password": "member-password-1"}, headers=POST), expect=401)
    listing = rec.put("accounts", owner.get("/api/admin/accounts", headers=GET), expect=200).json()["items"]
    kim = next(a for a in listing if a["login_id"] == "kim")
    rec.put("accounts_approve", owner.post(f"/api/admin/accounts/{kim['id']}/approve", headers=POST), expect=204)
    rec.put("accounts_error_invalid_state", owner.post(f"/api/admin/accounts/{kim['id']}/approve", headers=POST), expect=409)
    rec.put("accounts_after_approve", owner.get("/api/admin/accounts", headers=GET), expect=200)
    rec.put("accounts_login", member.post("/api/auth/login", json={"login_id": "kim", "password": "member-password-1"}, headers=POST), expect=204)
    rec.put("accounts_session_member", member.get("/api/session", headers=GET), expect=200)

    item = upload(rec, member, "mars.md", DOCS["mars.md"][3].encode(), "accounts_upload_member")
    assert item["result"] == "created"
    drain(0)
    rec.put("accounts_documents_member", member.get("/api/documents", headers=GET), expect=200)
    rec.put("accounts_error_forbidden", member.get("/api/admin/accounts", headers=GET), expect=403)
    rec.put("accounts_error_forbidden_backups", member.get("/api/admin/backups", headers=GET), expect=403)
    rec.put("accounts_audit_member", member.get("/api/audit", headers=GET), expect=200)
    rec.put("accounts_audit", owner.get("/api/audit", params={"limit": 50}, headers=GET), expect=200)
    rec.put("accounts_trash_member", member.get("/api/trash", headers=GET))

    # 소유자 로그인 지연: 한 번 틀리면 잠깐 기다리게 한다(auth.locked + retry_after_seconds)
    rec.put("accounts_error_bad_credentials", anon.post("/api/auth/login", json={"login_id": "owner", "password": "wrong-password"}, headers=POST), expect=401)
    rec.put("accounts_error_locked", anon.post("/api/auth/login", json={"login_id": "owner", "password": "owner-password-1"}, headers=POST), expect=401)
    rec.put("accounts_logout", member.post("/api/auth/logout", headers=POST), expect=204)
    rec.finish()
