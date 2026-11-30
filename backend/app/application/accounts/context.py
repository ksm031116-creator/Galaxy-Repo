"""요청마다 로그인한 계정을 알려 주는 도구. `current_actor` 가 `accounts` 모드에서 이것을 읽는다."""
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import replace

from app.application.audit.writer import Actor
from app.application.errors import AppError

MODE_SINGLE_OWNER = "single_owner"
MODE_ACCOUNTS = "accounts"


def parse_mode(raw: str | None) -> str:
    value = (raw or "").strip() or MODE_SINGLE_OWNER
    if value not in (MODE_SINGLE_OWNER, MODE_ACCOUNTS):
        raise ValueError(f"GA_AUTH_MODE must be single_owner or accounts, got: {value}")
    return value


class RequestActorProvider:
    """container 의 `current_actor`. single_owner 는 미리 만든 소유자, accounts 는 이 요청의 로그인 계정."""

    def __init__(self, mode: str, single_owner: Callable[[], Actor], context: ContextVar) -> None:
        self._mode = mode
        self._single = single_owner
        self._ctx = context

    def __call__(self) -> Actor:
        if self._mode == MODE_ACCOUNTS:
            actor = self._ctx.get()
            if actor is None:
                raise AppError("auth.required")
            return actor
        actor = self._single()
        return actor if actor.role else replace(actor, role="owner")
