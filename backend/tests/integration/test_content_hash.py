"""내용 지문은 겹칠 수 없다 (설계 §4.2, FR02). 휴지통 자료도 지문을 차지한다."""
import psycopg
import pytest


def test_same_content_hash_is_rejected_even_when_first_is_in_trash(conn):
    conn.execute("INSERT INTO documents (kind, content_hash, deleted_at) VALUES ('file', 'same', now())")
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute("INSERT INTO documents (kind, content_hash) VALUES ('file', 'same')")


def test_documents_without_hash_do_not_collide(conn):
    conn.execute("INSERT INTO documents (kind) VALUES ('url')")
    conn.execute("INSERT INTO documents (kind) VALUES ('url')")
