"""처음부터 끝까지(FastAPI 앱 + 진짜 PostgreSQL + 진짜 변환기 + 가짜 Embedder): 올리기 -> 변환 줄 한 번 -> 조각 확인."""
import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.http.app import create_app
from app.adapters.inbound.worker.main import build_worker
from app.application.ports.ingest import Article, FetchedPage
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings
from tests import samples

HEADERS = {"origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}


@pytest.fixture
def system(migrated_url, tmp_path, monkeypatch):
    real = os.environ.get("GA_TEST_MODELS_DIR")  # 지정하면 진짜 모델로 한 번 돌려 본다(수동 확인용)
    if not real:
        monkeypatch.setenv("GA_EMBEDDER", "fake")
    with psycopg.connect(migrated_url) as c:
        c.execute("DELETE FROM documents")
        c.execute("DELETE FROM jobs")
        c.execute("DELETE FROM app_settings")
        c.commit()
    env = {"DATABASE_URL": migrated_url, "ORIGINALS_DIR": str(tmp_path / "orig"), "MODELS_DIR": real or str(tmp_path / "m")}
    container = build_container(load_settings(env))
    client = TestClient(create_app(container), base_url="http://127.0.0.1:8000")
    worker = build_worker(container.settings, container)

    class Sys:
        pass

    s = Sys()
    s.client, s.container, s.url, s.tmp = client, container, migrated_url, tmp_path

    def run_ingest():
        n = 0
        while worker.lanes[0].run_once():
            n += 1
        return n

    s.run_ingest = run_ingest
    s.worker = worker
    return s


def q(s, sql, *params):
    with psycopg.connect(s.url) as c:
        return c.execute(sql, params).fetchall()


def upload(s, name, data, ctype="text/markdown"):
    r = s.client.post("/api/documents/files", files=[("files", (name, data, ctype))], headers=HEADERS)
    assert r.status_code == 200, r.text
    return r.json()["items"][0]


def test_upload_markdown_then_ingest_lane_creates_chunks(system):
    s = system
    body = "# 브랜드 리뉴얼\n\n" + "소비자 조사 결과를 정리한 문단입니다. " * 30
    item = upload(s, "사례.md", body.encode())
    assert item["result"] == "created" and item["document"]["status"] == "queued"
    doc_id = item["document"]["id"]
    assert q(s, "SELECT kind, lane, status FROM jobs WHERE document_id = %s", doc_id) == [("convert", "ingest", "queued")]
    assert q(s, "SELECT action FROM audit_log WHERE target_id = %s", doc_id) == [("document.created",)]

    assert s.run_ingest() == 1

    chunks = q(s, "SELECT ord, text FROM chunks WHERE document_id = %s ORDER BY ord", doc_id)
    assert chunks[0][0] == 0 and "사례.md" in chunks[0][1] and len(chunks) > 1
    assert q(s, "SELECT count(*) FROM chunk_embeddings e JOIN chunks c ON c.id = e.chunk_id WHERE c.document_id = %s",
             doc_id)[0][0] == len(chunks)
    assert q(s, "SELECT count(*) FROM chunks WHERE document_id = %s AND cardinality(bigrams) > 0", doc_id)[0][0] == len(chunks)
    status, detail = q(s, "SELECT status, status_detail FROM documents WHERE id = %s", doc_id)[0]
    assert (status, detail) == ("waiting_ai", "ai.no_token")  # 이 시험의 worker 에는 토큰이 없다
    assert q(s, "SELECT kind, lane, status FROM jobs WHERE document_id = %s AND kind = 'analyze'", doc_id) == [
        ("analyze", "ai", "queued")]
    d = s.client.get(f"/api/documents/{doc_id}").json()
    assert d["status"] == "waiting_ai" and d["converter"] == "text" and "소비자 조사" in d["body_markdown"]


def test_duplicate_and_in_trash(system):
    s = system
    first = upload(s, "a.md", b"# hello\n\nworld " * 10)
    again = upload(s, "b.md", b"# hello\n\nworld " * 10)
    assert again["result"] == "duplicate" and again["document"]["id"] == first["document"]["id"]
    assert s.client.delete(f"/api/documents/{first['document']['id']}", headers=HEADERS).status_code == 204
    assert upload(s, "c.md", b"# hello\n\nworld " * 10)["result"] == "in_trash"
    assert s.client.get("/api/documents").json()["total"] == 0


def test_hwpx_pdf_docx_through_the_whole_path(system):
    s = system
    results = {}
    for name, maker in (("한글.hwpx", samples.make_hwpx), ("a.pdf", samples.make_pdf), ("b.docx", samples.make_docx)):
        path = s.tmp / name
        maker(str(path))
        results[name] = upload(s, name, path.read_bytes(), "application/octet-stream")["document"]["id"]
    assert s.run_ingest() == 3
    for name, doc_id in results.items():
        status, detail = q(s, "SELECT status, status_detail FROM documents WHERE id = %s", doc_id)[0]
        assert status == "waiting_ai", (name, status, detail)
        assert q(s, "SELECT count(*) FROM chunks WHERE document_id = %s", doc_id)[0][0] >= 2


def test_unsupported_and_failed_conversion_stay_findable_by_name(system):
    s = system
    html = upload(s, "page.html", b"<html><script>alert(1)</script></html>")["document"]["id"]
    fake_hwp = upload(s, "옛문서.hwp", b"\xd0\xcf\x11\xe0" + b"\0" * 600)["document"]["id"]
    s.run_ingest()
    for doc_id, code in ((html, "convert.unsupported"), (fake_hwp, "convert.hwp_failed")):
        assert q(s, "SELECT status, status_detail FROM documents WHERE id = %s", doc_id) == [("convert_failed", code)]
        assert q(s, "SELECT ord FROM chunks WHERE document_id = %s", doc_id) == [(0,)]
    assert q(s, "SELECT text FROM chunks WHERE document_id = %s", fake_hwp)[0][0] == "옛문서.hwp"
    assert q(s, "SELECT payload->>'convert_reason' FROM jobs WHERE document_id = %s AND kind = 'analyze'", fake_hwp) == [
        ("convert.hwp_failed",)]


def test_memo_and_url(system):
    s = system

    class Fetcher:
        def fetch(self, url):
            return FetchedPage(url, "<html>x</html>")

    class Extractor:
        def extract(self, html, url):
            return Article("기사 제목", "기사 본문입니다. " * 20)

    pipeline = s.container.get("ingest_pipeline")
    pipeline._fetcher, pipeline._extractor = Fetcher(), Extractor()
    memo = s.client.post("/api/documents/memo", json={"title": "", "text": "회의록 내용입니다"}, headers=HEADERS)
    assert memo.status_code == 201 and memo.json()["document"]["title"] == "회의록 내용입니다"
    url = s.client.post("/api/documents/url", json={"url": "https://news.example.com/a"}, headers=HEADERS)
    assert url.status_code == 201
    bad = s.client.post("/api/documents/url", json={"url": "http://127.0.0.1:5432/"}, headers=HEADERS)
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "url.blocked"
    assert s.client.post("/api/documents/memo", json={"text": " "}, headers=HEADERS).json()["error"]["code"] == "memo.empty"
    assert s.run_ingest() == 2
    uid = url.json()["document"]["id"]
    assert q(s, "SELECT title, source_url FROM documents WHERE id = %s", uid) == [("기사 제목", "https://news.example.com/a")]
    assert q(s, "SELECT count(*) FROM chunks WHERE document_id = %s", uid)[0][0] >= 2


def test_patch_conflict_lock_and_reindex(system):
    s = system
    doc_id = upload(s, "p.md", ("# 문서\n\n본문 문단입니다. " * 20).encode())["document"]["id"]
    s.run_ingest()
    d = s.client.get(f"/api/documents/{doc_id}").json()
    r = s.client.patch(f"/api/documents/{doc_id}", json={"row_version": d["row_version"], "title": "새 제목",
                                                         "body_markdown": "# 새글\n\n완전히 다른 낱말 은하수 이야기"}, headers=HEADERS)
    assert r.status_code == 200 and r.json()["locks"]["title"] is True and r.json()["row_version"] == d["row_version"] + 1
    stale = s.client.patch(f"/api/documents/{doc_id}", json={"row_version": d["row_version"], "title": "x"}, headers=HEADERS)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "document.conflict"
    assert stale.json()["error"]["detail"]["current"]["title"] == "새 제목"
    assert q(s, "SELECT version_no FROM document_versions WHERE document_id = %s", doc_id) == [(1,)]
    assert s.run_ingest() == 1  # reindex(all)
    texts = [t for (t,) in q(s, "SELECT text FROM chunks WHERE document_id = %s ORDER BY ord", doc_id)]
    assert any("은하수" in t for t in texts) and not any("본문 문단입니다" in t for t in texts)


def test_original_download_is_safe(system):
    s = system
    doc_id = upload(s, "위험\r\n한글.html", b"<script>alert(1)</script>", "text/html")["document"]["id"]
    r = s.client.get(f"/api/documents/{doc_id}/original")
    assert r.status_code == 200 and r.content == b"<script>alert(1)</script>"
    cd = r.headers["content-disposition"]
    assert cd.startswith("attachment;") and "filename*=UTF-8''" in cd and "\n" not in cd and "\r" not in cd
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-security-policy"] == "sandbox"
    assert r.headers["content-type"].startswith("application/octet-stream")


def test_retry_and_reanalyze_and_missing(system):
    s = system
    doc_id = upload(s, "x.html", b"<html></html>")["document"]["id"]
    s.run_ingest()
    assert s.client.get(f"/api/documents/{doc_id}").json()["status"] == "convert_failed"
    r = s.client.post(f"/api/documents/{doc_id}/retry", headers=HEADERS)
    assert r.status_code == 202 and q(s, "SELECT kind FROM jobs WHERE id = %s", r.json()["job_id"]) == [("convert",)]
    s.run_ingest()
    r = s.client.post(f"/api/documents/{doc_id}/reanalyze", headers=HEADERS)
    assert r.status_code == 202 and q(s, "SELECT lane FROM jobs WHERE id = %s", r.json()["job_id"]) == [("ai",)]
    assert s.client.get("/api/documents/999999").json() == {"error": {"code": "document.not_found", "detail": {}}}
    assert s.client.post("/api/documents/999999/retry", headers=HEADERS).status_code == 404


def test_read_endpoints(system):
    s = system
    doc_id = upload(s, "g.md", b"# g\n\n" + b"text " * 100)["document"]["id"]
    cats = s.client.get("/api/categories").json()["items"]
    unc = [c for c in cats if c["is_uncategorized"]][0]
    assert unc["name"] == "미분류" and unc["document_count"] == 1 and unc["depth"] == 1
    g = s.client.get("/api/galaxy").json()
    star = [x for x in g["stars"] if x["document_id"] == doc_id][0]
    assert star["pending"] is True and len(star["position"]) == 3 and g["layout_version"] == 1
    st = s.client.get("/api/status").json()
    assert st["ai"] == {"available": False, "reason": "ai.no_token"}
    assert st["queue"]["ingest"] == 1 and st["documents"]["total"] == 1 and st["documents"]["processing"] == 1
    s.worker.scheduler.run_due()  # worker 가 토큰 여부를 적는다
    assert q(s, "SELECT value FROM app_settings WHERE key = 'ai.token_present'") == [(False,)]
    listed = s.client.get("/api/documents?limit=1").json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == doc_id


def test_purge_job_removes_expired_trash_and_original(system):
    s = system
    doc_id = upload(s, "z.md", b"# z\n\n" + b"zz " * 100)["document"]["id"]
    sha = q(s, "SELECT content_hash FROM documents WHERE id = %s", doc_id)[0][0]
    s.run_ingest()
    s.client.delete(f"/api/documents/{doc_id}", headers=HEADERS)
    with psycopg.connect(s.url) as c:
        c.execute("UPDATE documents SET purge_after = now() - interval '1 hour' WHERE id = %s", (doc_id,))
        c.execute("INSERT INTO jobs (kind, lane) VALUES ('purge', 'ingest')")
        c.commit()
    s.run_ingest()
    assert q(s, "SELECT count(*) FROM documents WHERE id = %s", doc_id)[0][0] == 0
    assert not s.container.get("blob_store").exists(sha)
    assert q(s, "SELECT target_title FROM audit_log WHERE target_id = %s AND action = 'document.purged'", doc_id) == [("z",)]


def test_requests_without_guard_headers_are_refused(system):
    r = system.client.post("/api/documents/memo", json={"text": "x"})
    assert r.status_code == 403
