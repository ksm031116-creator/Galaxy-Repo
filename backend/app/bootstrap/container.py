"""조립 상자. 진짜/가짜 도구를 고르는 유일한 곳(설계 §3.2-4)."""
from collections.abc import Callable
from typing import Any

import psycopg

from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.bootstrap.feature_registry import FEATURE_MODULES
from app.bootstrap.settings import Settings


CONNECT_TIMEOUT = 5  # 초


class Container:
    def __init__(self, settings: Settings, connect: Callable[[], Any] | None = None) -> None:
        self.settings = settings
        # 연결 시간 제한: 데이터베이스가 응답하지 않아도 /api/health 가 멈춰 있지 않는다.
        self._connect = connect or (lambda: psycopg.connect(settings.database_url, connect_timeout=CONNECT_TIMEOUT))
        self._provided: dict[str, Any] = {}

    def connect(self):
        return self._connect()

    def uow(self) -> PostgresUnitOfWork:
        return PostgresUnitOfWork(self._connect, REPOSITORY_FACTORIES)

    def provide(self, name: str, value: Any) -> None:
        if name in self._provided:
            raise ValueError(f"already provided: {name}")
        self._provided[name] = value

    def replace(self, name: str, value: Any) -> None:
        """이미 내놓은 것을 다른 것으로 바꾼다. 앞선 기능이 만든 기본 도구를 뒤 기능이 덮을 때만 쓴다."""
        if name not in self._provided:
            raise KeyError(name)
        self._provided[name] = value

    def get(self, name: str) -> Any:
        return self._provided[name]

    def get_optional(self, name: str) -> Any | None:
        return self._provided.get(name)

    def database_is_up(self) -> bool:
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1")
            return True
        except Exception:
            return False


def build_container(settings: Settings, connect: Callable[[], Any] | None = None) -> Container:
    container = Container(settings, connect)
    for module in FEATURE_MODULES:
        module.wire(container)
    return container
