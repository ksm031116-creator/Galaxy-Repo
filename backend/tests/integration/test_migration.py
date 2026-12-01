"""표 만들기 (설계 §4). NFR01."""
import psycopg
import pytest

from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.adapters.outbound.postgres.owner import ensure_owner

STEP1_TABLES = {
    "accounts", "app_settings", "documents", "document_texts", "document_versions", "chunks",
    "chunk_embeddings", "categories", "star_positions", "jobs", "audit_log", "change_sets",
    "change_items", "ai_usage",
}


def test_migration_creates_exactly_the_14_step1_tables(conn):
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE'"
    ).fetchall()
    names = {r[0] for r in rows} - {"alembic_version"}
    assert names == STEP1_TABLES | {"sessions", "papers", "objects", "object_stats", "change_marks", "diff_stats"} and len(STEP1_TABLES) == 14  # sessions(0010)와 papers·objects·object_stats·change_marks·diff_stats(0016) 는 뒤 단계에서 더한다


def test_0015_adds_category_root_id_with_a_set_null_foreign_key(conn):
    col = conn.execute("SELECT data_type, is_nullable FROM information_schema.columns "
                       "WHERE table_name='documents' AND column_name='category_root_id'").fetchone()
    assert col == ("bigint", "YES")
    fk = conn.execute("SELECT confdeltype, confrelid::regclass::text FROM pg_constraint "
                      "WHERE conrelid = 'documents'::regclass AND contype = 'f' AND "
                      "conkey = ARRAY[(SELECT attnum FROM pg_attribute WHERE attrelid = 'documents'::regclass "
                      "AND attname = 'category_root_id')]").fetchone()
    assert fk == ("n", "categories")  # ON DELETE SET NULL
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0016"  # 맨 뒤는 0016(diff_stats)


def test_vector_extension_and_gin_index_exist(conn):
    assert conn.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone()
    idx = conn.execute("SELECT indexdef FROM pg_indexes WHERE indexname='chunks_bigrams_gin'").fetchone()
    assert idx and "USING gin (bigrams)" in idx[0]


def test_migration_is_idempotent_when_run_again(migrated_url):
    upgrade_to_head(migrated_url)  # 이미 최신이면 아무 일도 없다


def test_uncategorized_category_exists_once(conn):
    rows = conn.execute("SELECT name FROM categories WHERE created_by_kind='system'").fetchall()
    assert rows == [("미분류",)]


def test_owner_row_is_created_once_as_setup_pending(migrated_url):
    with psycopg.connect(migrated_url) as c:
        assert ensure_owner(c, "sam") is True
        assert ensure_owner(c, "other") is False  # 소유자는 한 명, ID 는 처음 것을 유지
        rows = c.execute("SELECT login_id, role, status, password_hash FROM accounts").fetchall()
        assert rows == [("sam", "owner", "setup_pending", None)]
        with pytest.raises(psycopg.errors.UniqueViolation):
            c.execute("INSERT INTO accounts (login_id, role, status) VALUES ('x', 'owner', 'approved')")
