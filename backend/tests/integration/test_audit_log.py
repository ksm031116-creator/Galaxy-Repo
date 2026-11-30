"""변경 로그 보호 장치 (설계 §4.2, FR62): 고치기·지우기·비우기를 막는다."""
import psycopg
import pytest


@pytest.fixture
def entry(conn):
    conn.execute(
        "INSERT INTO audit_log (actor_kind, actor_login_id, action, target_title) VALUES ('user','owner','add','제목')"
    )
    conn.commit()


def test_insert_is_allowed(conn, entry):
    assert conn.execute("SELECT count(*) FROM audit_log").fetchone()[0] >= 1


@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log", "TRUNCATE audit_log"],
)
def test_update_delete_truncate_are_blocked(conn, entry, statement):
    with pytest.raises(psycopg.errors.RestrictViolation):
        conn.execute(statement)
    conn.rollback()
    assert conn.execute("SELECT count(*) FROM audit_log WHERE action='add'").fetchone()[0] >= 1
