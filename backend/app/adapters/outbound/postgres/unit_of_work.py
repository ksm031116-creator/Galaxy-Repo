"""PostgreSQL 트랜잭션 UnitOfWork. 저장소는 factories 에 등록된 이름의 속성으로 꺼낸다."""
from collections.abc import Callable, Mapping


class PostgresUnitOfWork:
    def __init__(self, connect: Callable[[], object], factories: Mapping[str, Callable[[object], object]]) -> None:
        self._connect = connect
        self._factories = factories
        self._conn = None
        self._repos: dict[str, object] = {}

    def __enter__(self) -> "PostgresUnitOfWork":
        self._conn = self._connect()
        self._repos = {}
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()
            self._conn = None
            self._repos = {}

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def __getattr__(self, name: str):
        if name.startswith("_") or name not in self._factories:
            raise AttributeError(name)
        if self._conn is None:
            raise RuntimeError(f"use 'with uow:' before accessing uow.{name}")
        if name not in self._repos:
            self._repos[name] = self._factories[name](self._conn)
        return self._repos[name]
