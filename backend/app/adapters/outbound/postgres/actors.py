"""1단계는 모든 요청이 미리 만들어 둔 소유자가 한 것으로 본다(설계 §10.1). 2단계 계정 기능이 이것을 대신한다."""
from collections.abc import Callable

from app.application.audit.writer import Actor


class OwnerActorProvider:
    def __init__(self, connect: Callable) -> None:
        self._connect = connect
        self._cached: Actor | None = None

    def __call__(self) -> Actor:
        if self._cached is None:
            conn = self._connect()
            try:
                row = conn.execute("SELECT id, login_id FROM accounts WHERE role = 'owner'").fetchone()
            finally:
                conn.close()
            if row is None:
                return Actor(kind="user", account_id=None, login_id=None)
            self._cached = Actor(kind="user", account_id=row[0], login_id=row[1])
        return self._cached
