"""0002 표 규칙: 자리 번호 겹침 금지, 미분류 하나와 보호, 파일 자료의 지문, 로그인 ID 대소문자 (코드 리뷰)."""
import psycopg
import pytest

from tests.eval.seed import uncategorized_id


def _fails(conn, sql, params=()):
    with pytest.raises(psycopg.Error):
        with conn.transaction():
            conn.execute(sql, params)


def test_slot_index_cannot_repeat_but_null_can(conn):
    conn.execute("INSERT INTO categories (name, slot_index) VALUES ('가', 901)")
    _fails(conn, "INSERT INTO categories (name, slot_index) VALUES ('나', 901)")
    conn.execute("INSERT INTO categories (name) VALUES ('다'), ('라')")


def test_there_is_exactly_one_system_uncategorized_category(conn):
    n = conn.execute("SELECT count(*) FROM categories WHERE created_by_kind = 'system'").fetchone()[0]
    assert n == 1
    _fails(conn, "INSERT INTO categories (name, description, created_by_kind) VALUES ('미분류2', 'uncategorized', 'system')")


def test_uncategorized_cannot_be_deleted_soft_deleted_or_merged(conn):
    unc = uncategorized_id(conn)
    other = conn.execute("INSERT INTO categories (name) VALUES ('흡수')RETURNING id").fetchone()[0]
    _fails(conn, "DELETE FROM categories WHERE id = %s", (unc,))
    _fails(conn, "UPDATE categories SET deleted_at = now() WHERE id = %s", (unc,))
    _fails(conn, "UPDATE categories SET merged_into_id = %s WHERE id = %s", (other, unc))
    _fails(conn, "UPDATE categories SET created_by_kind = 'ai' WHERE id = %s", (unc,))
    conn.execute("UPDATE categories SET name = '미분류' WHERE id = %s", (unc,))  # 다른 칸은 고칠 수 있다


def test_file_documents_need_a_content_hash(conn):
    _fails(conn, "INSERT INTO documents (kind, original_name) VALUES ('file', 'a.pdf')")
    conn.execute("INSERT INTO documents (kind, source_url) VALUES ('url', 'https://example.com')")


def test_login_id_is_unique_ignoring_case(conn):
    conn.execute("INSERT INTO accounts (login_id, role, status) VALUES ('Kim', 'member', 'pending')")
    _fails(conn, "INSERT INTO accounts (login_id, role, status) VALUES ('kim', 'member', 'pending')")
