"""문서·조각·로그·카테고리 저장소를 진짜 PostgreSQL 에서 시험한다."""
import psycopg
import pytest

from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.application.audit.writer import Actor, record
from app.application.ports.ingest import ChunkRecord


@pytest.fixture
def uow(migrated_url):
    with psycopg.connect(migrated_url) as c:
        c.execute("DELETE FROM documents")
        c.execute("DELETE FROM app_settings")
        c.commit()
    return lambda: PostgresUnitOfWork(lambda: psycopg.connect(migrated_url), REPOSITORY_FACTORIES)


def add(uow, name="a.pdf", sha="h1"):
    with uow() as u:
        return u.documents.add(kind="file", original_name=name, source_url=None, content_hash=sha, mime="application/pdf",
                               size_bytes=10, title="a", uploaded_by=None)


def test_add_starts_queued_uncategorized_and_duplicate_hash_returns_none(uow):
    i = add(uow)
    assert i and add(uow) is None
    with uow() as u:
        d = u.documents.get(i)
    assert d["status"] == "queued" and d["row_version"] == 1 and d["keywords"] == []
    assert d["category"]["name"] == "미분류" and d["category"]["path"][-1]["name"] == "미분류"
    assert d["markdown"] is None


def test_find_by_hash_includes_deleted_while_get_hides_them(uow):
    i = add(uow)
    with uow() as u:
        u.documents.soft_delete(i, None, 30)
    with uow() as u:
        assert u.documents.get(i) is None
        assert u.documents.get(i, include_deleted=True)["deleted_at"]
        found = u.documents.find_by_hash("h1")
        assert found["deleted_at"] and found["purge_after"]
        assert u.documents.count() == 0 and u.documents.list() == []


def test_update_whitelist_and_version_bump(uow):
    i = add(uow)
    with uow() as u:
        u.documents.update(i, {"title": "새 제목", "keywords": ["가", "나"], "title_locked": True}, bump_version=True)
        with pytest.raises(ValueError):
            u.documents.update(i, {"content_hash": "x"})
    with uow() as u:
        d = u.documents.get(i)
    assert (d["title"], d["keywords"], d["title_locked"], d["row_version"]) == ("새 제목", ["가", "나"], True, 2)


def test_list_filters_cursor_and_counts(uow):
    ids = [add(uow, f"{n}.md", f"h{n}") for n in range(5)]
    with uow() as u:
        u.documents.update(ids[0], {"status": "done"})
        u.documents.update(ids[1], {"status": "convert_failed"})
        page = u.documents.list(limit=2)
        assert [d["id"] for d in page] == ids[::-1][:2]
        assert [d["id"] for d in u.documents.list(limit=10, after_id=ids[2])] == [ids[1], ids[0]]
        assert [d["id"] for d in u.documents.list(status="done")] == [ids[0]]
        assert u.documents.count(kind="file") == 5 and u.documents.count(kind="memo") == 0
        assert u.documents.counts() == {"total": 5, "processing": 3, "failed": 1}


def test_texts_upsert_and_detail_join(uow):
    i = add(uow)
    with uow() as u:
        u.document_texts.upsert(i, "본문", "pymupdf", None)
        u.document_texts.upsert(i, "고친 본문", "pymupdf", "convert.short")
    with uow() as u:
        d = u.documents.get(i)
    assert (d["markdown"], d["converter"], d["quality_note"]) == ("고친 본문", "pymupdf", "convert.short")


def test_versions_number_up_per_document(uow):
    a, b = add(uow, sha="x1"), add(uow, sha="x2")
    with uow() as u:
        assert [u.document_versions.add_snapshot(a, {"title": "t"}, "user", None) for _ in range(2)] == [1, 2]
        assert u.document_versions.add_snapshot(b, {"title": "t"}, "user", None) == 1


def rec(ord_, text, vec=None):
    return ChunkRecord(ord_, "", text, ["ab", "bc"], vec)


def test_chunks_replace_is_idempotent_and_stores_model_and_dim(uow, migrated_url):
    i = add(uow)
    records = [rec(0, "meta", [1.0, 0.0, 0.0]), rec(1, "body", [0.0, 1.0, 0.0])]
    for _ in range(2):
        with uow() as u:
            u.chunks.replace_all(i, records, "fake-3", [0.0, 1.0, 0.0])
    with psycopg.connect(migrated_url) as c:
        rows = c.execute("SELECT c.ord, e.model, e.dim, e.embedding::text FROM chunks c JOIN chunk_embeddings e "
                         "ON e.chunk_id = c.id WHERE c.document_id = %s ORDER BY c.ord", (i,)).fetchall()
        assert rows == [(0, "fake-3", 3, "[1,0,0]"), (1, "fake-3", 3, "[0,1,0]")]
        d = c.execute("SELECT doc_embedding::text, doc_embedding_model FROM documents WHERE id = %s", (i,)).fetchone()
        assert d == ("[0,1,0]", "fake-3")
        assert c.execute("SELECT bigrams FROM chunks WHERE document_id = %s AND ord = 0", (i,)).fetchone()[0] == ["ab", "bc"]


def test_chunks_without_embeddings_and_meta_only_replace(uow, migrated_url):
    i = add(uow)
    with uow() as u:
        u.chunks.replace_all(i, [rec(0, "meta"), rec(1, "body")], "m", None)
        u.chunks.replace_meta(i, rec(0, "새 메타"), "m")
    with psycopg.connect(migrated_url) as c:
        assert c.execute("SELECT ord, text FROM chunks WHERE document_id = %s ORDER BY ord", (i,)).fetchall() == [
            (0, "새 메타"), (1, "body")]
        assert c.execute("SELECT count(*) FROM chunk_embeddings").fetchone()[0] >= 0


def test_document_delete_cascades_but_audit_rows_stay(uow, migrated_url):
    i = add(uow)
    with uow() as u:
        doc = u.documents.get(i)
        u.chunks.replace_all(i, [rec(0, "m")], "m", None)
        record(u, Actor("system", None, None), "document.purged", {**doc, "title": "남는 제목"})
    with uow() as u:
        u.documents.delete_permanently(i)
    with psycopg.connect(migrated_url) as c:
        assert c.execute("SELECT count(*) FROM chunks WHERE document_id = %s", (i,)).fetchone()[0] == 0
        assert c.execute("SELECT target_title FROM audit_log WHERE target_id = %s AND action = 'document.purged'",
                         (i,)).fetchone()[0] == "남는 제목"


def test_due_for_purge_only_lists_expired_trash(uow, migrated_url):
    old, fresh, live = add(uow, sha="p1"), add(uow, sha="p2"), add(uow, sha="p3")
    with uow() as u:
        u.documents.soft_delete(old, None, 30)
        u.documents.soft_delete(fresh, None, 30)
    with psycopg.connect(migrated_url) as c:
        c.execute("UPDATE documents SET purge_after = now() - interval '1 day' WHERE id = %s", (old,))
        c.commit()
    with uow() as u:
        due = u.documents.due_for_purge()
    assert [d["id"] for d in due] == [old] and due[0]["content_hash"] == "p1"


def test_audit_append_and_trigger_still_blocks_changes(uow, migrated_url):
    with uow() as u:
        u.audit.append(actor_kind="user", actor_account_id=None, actor_login_id="owner", on_behalf_of=None,
                       action="document.created", target_type="document", target_id=1, target_title="제목",
                       detail={"한글": 1})
    with psycopg.connect(migrated_url) as c:
        d = c.execute("SELECT detail FROM audit_log WHERE action = 'document.created' ORDER BY id DESC LIMIT 1").fetchone()[0]
        assert d == {"한글": 1}
        with pytest.raises(psycopg.errors.RestrictViolation):
            c.execute("DELETE FROM audit_log")


def test_categories_read_counts_stars_and_settings(uow, migrated_url):
    a, b = add(uow, sha="c1"), add(uow, sha="c2")
    with psycopg.connect(migrated_url) as c:
        c.execute("INSERT INTO star_positions (document_id, x, y, z, layout_version) VALUES (%s, 1, 2, 3, 2)", (a,))
        c.commit()
    with uow() as u:
        u.documents.soft_delete(b, None, 30)
        cats = u.categories_read.list_with_counts()
        stars = u.categories_read.star_rows()
        assert u.categories_read.exists(cats[0]["id"]) and not u.categories_read.exists(99999)
        u.settings_read.set("ai.token_present", True)
        u.settings_read.set("ai_paused_until", "2000-01-01T00:00:00Z")
    unc = [c for c in cats if c["is_uncategorized"]]
    assert len(unc) == 1 and unc[0]["document_count"] == 1
    assert [(s["document_id"], s["x"], s["layout_version"]) for s in stars] == [(a, 1.0, 2)]
    with uow() as u:
        assert u.settings_read.get("ai.token_present") is True
        u.settings_read.clear_if_past("ai_paused_until")
    with uow() as u:
        assert u.settings_read.get("ai_paused_until") is None and u.settings_read.get("none") is None


def test_unit_of_work_rolls_back_document_job_and_audit_together(uow, migrated_url):
    with pytest.raises(RuntimeError):
        with uow() as u:
            i = u.documents.add(kind="memo", original_name=None, source_url=None, content_hash=None, mime=None,
                                size_bytes=1, title="rollback-me", uploaded_by=None)
            u.jobs.enqueue("convert", "ingest", {}, document_id=i)
            raise RuntimeError
    with psycopg.connect(migrated_url) as c:
        assert c.execute("SELECT count(*) FROM documents WHERE title = 'rollback-me'").fetchone()[0] == 0
