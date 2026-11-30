"""UnitOfWork: 저장소는 속성으로, 블록이 끝나면 전부 저장 또는 전부 취소."""
import pytest

from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork


class Conn:
    def __init__(self):
        self.log = []

    def commit(self):
        self.log.append("commit")

    def rollback(self):
        self.log.append("rollback")

    def close(self):
        self.log.append("close")


def make(conn):
    return PostgresUnitOfWork(lambda: conn, {"documents": lambda c: ("docs", c)})


def test_repository_is_an_attribute_bound_to_the_connection():
    conn = Conn()
    with make(conn) as uow:
        assert uow.documents == ("docs", conn)
        assert uow.documents is uow.documents


def test_commit_on_success_rollback_on_error_and_always_close():
    ok, bad = Conn(), Conn()
    with make(ok):
        pass
    with pytest.raises(ValueError):
        with make(bad):
            raise ValueError
    assert ok.log == ["commit", "close"] and bad.log == ["rollback", "close"]


def test_unknown_repository_and_use_outside_block_fail_clearly():
    uow = make(Conn())
    with pytest.raises(AttributeError):
        uow.categories
    with pytest.raises(RuntimeError):
        uow.documents
