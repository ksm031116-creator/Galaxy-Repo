"""PostgreSQL 위에서: papers 표, 버전·관련 자료 저장소, 논문 가져오기, 백업 왕복(FR71, FR80~82, FR33, FR73)."""
import io
import os
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app.adapters.inbound.http.app import create_app
from app.adapters.inbound.worker.main import build_worker
from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.application.ingest.indexing import Indexer
from app.application.papers.service import PaperFetchService
from app.application.ports.jobs import Job
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings
from app.domain.paper_records import PaperInfo
from tests.unit.fakes import ACTOR
from tests.unit.fakes_lane import FakeCatalog, FakeDownloader, FakePageFetcher

HEADERS = {"origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive", "host": "127.0.0.1:8000"}
PDF = b"%PDF-1.7\n" + b"hello paper " * 50
ARXIV = PaperInfo(title="Sample Paper", authors=("Alice Kim", "Bob Lee"), year=2024, venue="arXiv",
                  doi="10.1000/s", arxiv_id="2401.00001", landing_url="https://arxiv.org/abs/2401.00001",
                  pdf_url="https://arxiv.org/pdf/2401.00001", open_access=True, source="arxiv")


@pytest.fixture
def system(tmp_path, monkeypatch):
    admin = os.environ.get("TEST_ADMIN_DATABASE_URL")
    if not admin:
        pytest.skip("TEST_ADMIN_DATABASE_URL is not set")
    name = "test_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.rsplit("/", 1)[0] + "/" + name
    upgrade_to_head(url)
    monkeypatch.setenv("GA_EMBEDDER", "fake")
    monkeypatch.setenv("BACKUPS_DIR", str(tmp_path / "backups"))
    container = build_container(load_settings({"DATABASE_URL": url, "ORIGINALS_DIR": str(tmp_path / "orig"),
                                               "MODELS_DIR": str(tmp_path / "m")}))
    worker = build_worker(container.settings, container)

    class S:
        pass

    s = S()
    s.url, s.container, s.worker, s.tmp = url, container, worker, tmp_path
    s.client = TestClient(create_app(container), base_url="http://127.0.0.1:8000")
    s.actor = container.get("current_actor")()

    def run_ingest():
        n = 0
        while worker.lanes[0].run_once():
            n += 1
        return n

    s.run_ingest = run_ingest
    s.q = lambda query, *p: _q(url, query, *p)
    yield s
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def _q(url, query, *params):
    with psycopg.connect(url) as c:
        return c.execute(query, params).fetchall()


def upload(s, name, text):
    r = s.container.get("intake_service").upload_file(s.actor, name, None, io.BytesIO(text.encode()))
    return r["document"]["id"]


def test_migration_creates_papers_table_with_cascade(system):
    s = system
    cols = {r[0] for r in s.q("SELECT column_name FROM information_schema.columns WHERE table_name = 'papers'")}
    assert {"document_id", "title", "authors", "year", "venue", "doi", "arxiv_id", "landing_url", "pdf_url",
            "open_access", "license"} <= cols
    i = upload(s, "a.md", "# a\n" + "본문 " * 80)
    s.run_ingest()
    s.q("SELECT 1")
    with psycopg.connect(s.url) as c:
        c.execute("INSERT INTO papers (document_id, title) VALUES (%s, 't')", (i,))
        c.execute("DELETE FROM documents WHERE id = %s", (i,))
        assert c.execute("SELECT count(*) FROM papers").fetchone()[0] == 0


def test_version_restore_end_to_end_over_http(system):
    s = system
    i = upload(s, "v.md", "# v\n" + "원래 본문 " * 60)
    s.run_ingest()
    doc = s.client.get(f"/api/documents/{i}").json()
    r = s.client.patch(f"/api/documents/{i}", headers=HEADERS,
                       json={"row_version": doc["row_version"], "title": "새 제목", "body_markdown": "새 본문 " * 60})
    assert r.status_code == 200
    s.run_ingest()
    versions = s.client.get(f"/api/documents/{i}/versions").json()["items"]
    assert [v["version_no"] for v in versions] == [1] and versions[0]["fields"] == ["title", "body_markdown"]
    one = s.client.get(f"/api/documents/{i}/versions/1").json()
    assert one["snapshot"]["title"] == "v" and one["snapshot"]["category"]["name"] == "미분류"
    out = s.client.post(f"/api/documents/{i}/versions/1/restore", headers=HEADERS)
    assert out.status_code == 200 and out.json()["title"] == "v" and out.json()["row_version"] == 3
    assert "원래 본문" in out.json()["body_markdown"]
    s.run_ingest()  # reindex
    assert s.q("SELECT count(*) FROM document_versions WHERE document_id = %s", i)[0][0] == 2
    assert ("document.version_restored",) in s.q("SELECT action FROM audit_log WHERE target_id = %s", i)
    assert s.client.post(f"/api/documents/{i}/versions/9/restore", headers=HEADERS).status_code == 404
    assert s.client.get("/api/documents/999/versions").status_code == 404


def test_restore_with_deleted_category_goes_to_uncategorized(system):
    s = system
    i = upload(s, "c.md", "# c\n" + "x " * 100)
    s.run_ingest()
    with psycopg.connect(s.url) as c:
        cat = c.execute("INSERT INTO categories (name, created_by_kind) VALUES ('임시','ai') RETURNING id").fetchone()[0]
        c.execute("UPDATE documents SET category_id = %s WHERE id = %s", (cat, i))
        c.commit()
    d = s.client.get(f"/api/documents/{i}").json()
    s.client.patch(f"/api/documents/{i}", headers=HEADERS, json={"row_version": d["row_version"], "title": "바뀜"})
    with psycopg.connect(s.url) as c:
        c.execute("UPDATE categories SET deleted_at = now() WHERE id = %s", (cat,))
        c.commit()
    out = s.client.post(f"/api/documents/{i}/versions/1/restore", headers=HEADERS).json()
    assert out["category"]["name"] == "미분류" and out["restore_notes"] == ["version.category_missing"]


def test_related_symmetric_on_postgres(system):
    s = system
    a, b, c = (upload(s, f"{n}.md", f"# {n}\n" + f"{n} 내용 " * 60) for n in "abc")
    s.run_ingest()
    model = "fake-hash-8"
    vecs = {a: "[1,0,0,0,0,0,0,0]", b: "[0.9,0.1,0,0,0,0,0,0]", c: "[0,1,0,0,0,0,0,0]"}
    with psycopg.connect(s.url) as conn:
        for i, v in vecs.items():
            conn.execute("UPDATE documents SET doc_embedding = %s::vector, doc_embedding_model = %s WHERE id = %s",
                         (v, model, i))
        conn.commit()
    ids = lambda i: [x["document"]["id"] for x in s.client.get(f"/api/documents/{i}/related").json()["items"]]  # noqa: E731
    assert ids(a) == [b] and ids(b) == [a] and ids(c) == []
    d = s.client.get(f"/api/documents/{a}/related?limit=1").json()["items"][0]
    assert 0.55 <= d["score"] <= 1.0
    s.client.delete(f"/api/documents/{b}", headers=HEADERS)
    assert ids(a) == []  # 휴지통 자료는 뺀다


def test_related_falls_back_to_mean_of_chunk_embeddings_and_empty_without(system):
    s = system
    a, b = upload(s, "a.md", "# a\n" + "같은 글 " * 80), upload(s, "b.md", "# a\n" + "같은 글 " * 80 + "!")
    s.run_ingest()
    with psycopg.connect(s.url) as conn:
        conn.execute("UPDATE documents SET doc_embedding = NULL, doc_embedding_model = NULL")
        conn.execute("DELETE FROM chunk_embeddings WHERE chunk_id IN (SELECT id FROM chunks WHERE document_id = %s)", (b,))
        conn.commit()
    items = s.client.get(f"/api/documents/{a}/related").json()["items"]
    assert items == []  # b 에는 숫자가 없다
    assert s.client.get(f"/api/documents/{b}/related").json()["items"] == []
    assert s.client.get("/api/documents/999/related").status_code == 404


def paper_service(s, catalog, downloader, pages=None):
    c = s.container
    return PaperFetchService(c.uow, c.get("blob_store"), catalog, downloader, pages or FakePageFetcher(),
                             Indexer(c.uow, c.get("embedder")), ai_available=False)


def test_paper_import_over_http_then_fetch_then_convert(system):
    s = system
    r = s.client.post("/api/papers", headers=HEADERS, json={"url": "https://arxiv.org/abs/2401.00001"})
    assert r.status_code == 201 and r.json()["document"]["kind"] == "paper"
    i = r.json()["document"]["id"]
    assert s.client.post("/api/papers", headers=HEADERS, json={"url": "http://127.0.0.1/x"}).status_code == 400
    job = s.q("SELECT id, payload FROM jobs WHERE kind = 'paper_fetch'")[0]
    svc = paper_service(s, FakeCatalog(arxiv=ARXIV), FakeDownloader({"https://arxiv.org/pdf/2401.00001": PDF}))
    svc.handle_paper_fetch(Job(job[0], "paper_fetch", "ingest", job[1], i, 1))
    detail = s.client.get(f"/api/documents/{i}").json()
    assert detail["paper"]["arxiv_id"] == "2401.00001" and detail["paper"]["authors"] == ["Alice Kim", "Bob Lee"]
    assert detail["paper"]["year"] == 2024 and detail["has_original"] is True and detail["title"] == "Sample Paper"
    assert s.client.get(f"/api/documents/{i}/original").status_code == 200
    assert s.q("SELECT kind, lane FROM jobs WHERE kind = 'convert'") == [("convert", "ingest")]


def test_paper_without_open_access_and_not_found_over_http(system):
    s = system
    closed = PaperInfo(title="Closed", authors=("Z",), year=2020, doi="10.1000/c", source="openalex")
    i = s.client.post("/api/papers", headers=HEADERS, json={"url": "doi:10.1000/c"}).json()["document"]["id"]
    paper_service(s, FakeCatalog(openalex=closed), FakeDownloader()).handle_paper_fetch(
        Job(1, "paper_fetch", "ingest", {"document_id": i, "url": "https://doi.org/10.1000/c"}, i, 1))
    d = s.client.get(f"/api/documents/{i}").json()
    assert d["status"] == "convert_failed" and d["status_detail"] == "paper.no_open_access"
    assert d["has_original"] is False and d["paper"]["open_access"] is False and d["paper"]["title"] == "Closed"
    j = s.client.post("/api/papers", headers=HEADERS, json={"url": "https://arxiv.org/abs/2401.99999"}).json()["document"]["id"]
    paper_service(s, FakeCatalog(), FakeDownloader()).handle_paper_fetch(
        Job(2, "paper_fetch", "ingest", {"document_id": j, "url": "https://arxiv.org/abs/2401.99999"}, j, 1))
    d2 = s.client.get(f"/api/documents/{j}").json()
    assert d2["status"] == "convert_failed" and d2["status_detail"] == "paper.not_found" and d2["paper"] is None
    assert s.client.get("/api/documents/%d" % i).json()["kind"] == "paper"
    assert s.q("SELECT count(*) FROM chunks WHERE document_id = %s AND ord = 0", j)[0][0] == 1  # 이름으로 찾을 수 있다


def test_paper_duplicate_pdf_attaches_to_existing_document(system):
    s = system
    existing = s.container.get("intake_service").upload_file(s.actor, "mine.pdf", None, io.BytesIO(PDF))["document"]["id"]
    i = s.client.post("/api/papers", headers=HEADERS, json={"url": "https://arxiv.org/abs/2401.00001"}).json()["document"]["id"]
    paper_service(s, FakeCatalog(arxiv=ARXIV), FakeDownloader({"https://arxiv.org/pdf/2401.00001": PDF})).handle_paper_fetch(
        Job(1, "paper_fetch", "ingest", {"document_id": i, "url": "https://arxiv.org/abs/2401.00001"}, i, 1))
    assert s.q("SELECT count(*) FROM documents WHERE id = %s", i)[0][0] == 0
    assert s.client.get(f"/api/documents/{existing}").json()["paper"]["doi"] == "10.1000/s"
    assert ("paper.merged",) in s.q("SELECT action FROM audit_log")


def test_backup_round_trip_restores_documents_originals_and_search_index(system):
    s = system
    ids = [upload(s, f"d{n}.md", f"# d{n}\n" + f"문서 {n} 의 내용입니다. " * 40) for n in range(3)]
    s.run_ingest()
    before = {
        "docs": s.q("SELECT id, title, content_hash FROM documents ORDER BY id"),
        "chunks": s.q("SELECT document_id, ord, text, bigrams FROM chunks ORDER BY document_id, ord"),
        "emb": s.q("SELECT count(*) FROM chunk_embeddings")[0][0],
    }
    hashes = [r[2] for r in before["docs"]]
    orig = s.tmp / "orig"
    assert all((orig / h[:2] / h).is_file() for h in hashes) and before["emb"] > 0

    r = s.client.post("/api/admin/backups", headers=HEADERS)
    assert r.status_code == 202
    s.run_ingest()
    items = s.client.get("/api/admin/backups").json()["items"]
    assert len(items) == 1 and items[0]["size_bytes"] > 0 and items[0]["name"].startswith("backup-")
    name = items[0]["name"]

    import tarfile
    with tarfile.open(s.tmp / "backups" / name) as tar:
        names = tar.getnames()
    assert "db.pgdump" in names and "manifest.json" in names and all(n.startswith("originals/") for n in names[2:])
    assert not any(".env" in n or "claude" in n or "models" in n for n in names)

    newer = upload(s, "after.md", "# 백업 뒤 자료\n" + "x " * 100)  # 백업 뒤에 생긴 것은 복원하면 사라진다
    s.run_ingest()
    with psycopg.connect(s.url) as c:  # 데이터를 지운다(변경 로그는 지워지지 않는 표다)
        c.execute("DELETE FROM documents")
        c.commit()
    for h in hashes:
        os.remove(orig / h[:2] / h)
    assert s.q("SELECT count(*) FROM documents")[0][0] == 0 and s.q("SELECT count(*) FROM chunks")[0][0] == 0

    result = s.container.get("backup_service").restore(name)
    assert result.original_files == 3
    assert s.q("SELECT id, title, content_hash FROM documents ORDER BY id") == before["docs"]
    assert s.q("SELECT document_id, ord, text, bigrams FROM chunks ORDER BY document_id, ord") == before["chunks"]
    assert s.q("SELECT count(*) FROM chunk_embeddings")[0][0] == before["emb"]
    assert all((orig / h[:2] / h).is_file() for h in hashes) and newer not in [r[0] for r in before["docs"]]
    actions = [r[0] for r in s.q("SELECT action FROM audit_log ORDER BY id")]
    assert actions[-1] == "backup.restored" and "backup.requested" in actions  # created 는 덤프 뒤에 쓰이므로 묶음에는 없다
    # 검색 색인이 살아 있다: 복원한 자료에서 두 글자 묶음으로 조각을 찾는다
    assert s.q("SELECT count(*) FROM chunks WHERE bigrams @> ARRAY[%s]", before["chunks"][1][3][0])[0][0] >= 1
    assert ids and s.client.get(f"/api/documents/{ids[0]}").status_code == 200


def test_restore_rejects_bad_archives_and_changes_nothing(system, tmp_path):
    s = system
    from app.application.errors import AppError
    upload(s, "a.md", "# a\n" + "내용 " * 80)
    s.run_ingest()
    bad = s.tmp / "backups"
    bad.mkdir(exist_ok=True)
    import tarfile
    evil = bad / "backup-20260101-0000.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        data = tmp_path / "x"
        data.write_bytes(b"x")
        tar.add(data, arcname="../../etc/evil")
    for arg in (evil.name, "backup-20990101-0000.tar.gz"):
        with pytest.raises(AppError):
            s.container.get("backup_service").restore(arg)
    garbage = bad / "backup-20260102-0000.tar.gz"
    garbage.write_bytes(b"not a tar")
    with pytest.raises(AppError) as e:
        s.container.get("backup_service").restore(garbage.name)
    assert e.value.code == "backup.invalid" and s.q("SELECT count(*) FROM documents")[0][0] == 1


def test_trash_blocks_version_restore_and_papers_follow_the_document(system):
    s = system
    i = upload(s, "t.md", "# t\n" + "내용 " * 80)
    s.run_ingest()
    with psycopg.connect(s.url) as c:
        c.execute("INSERT INTO papers (document_id, title, authors) VALUES (%s, 'P', ARRAY['A'])", (i,))
        c.commit()
    d = s.client.get(f"/api/documents/{i}").json()
    s.client.patch(f"/api/documents/{i}", headers=HEADERS, json={"row_version": d["row_version"], "title": "바뀜"})
    assert s.client.delete(f"/api/documents/{i}", headers=HEADERS).status_code == 204
    assert s.client.post(f"/api/documents/{i}/versions/1/restore", headers=HEADERS).status_code == 404
    assert s.client.get(f"/api/documents/{i}/versions").status_code == 404
    assert s.q("SELECT count(*) FROM papers WHERE document_id = %s", i)[0][0] == 1  # 휴지통에서도 남는다
    assert s.client.post(f"/api/trash/{i}/restore", headers=HEADERS).status_code == 200
    assert s.client.get(f"/api/documents/{i}").json()["paper"]["title"] == "P"
    assert s.client.post(f"/api/documents/{i}/versions/1/restore", headers=HEADERS).status_code == 200
    s.client.delete(f"/api/documents/{i}", headers=HEADERS)
    assert s.client.delete(f"/api/trash/{i}", headers=HEADERS).status_code == 204
    assert s.q("SELECT count(*) FROM papers")[0][0] == 0  # 완전 삭제하면 같이 지워진다
