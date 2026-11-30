"""계정 기능이 쓰는 바깥 도구 포트들. 저장소(uow.accounts, uow.sessions)의 모양은 아래 설명을 따른다.

uow.accounts: get(id, for_update), find_by_login(login_id, for_update), get_owner(for_update), count_pending(),
  create_pending(login_id, password_hash, now) -> id|None, reset_to_pending(id, password_hash),
  set_status(id, status), complete_owner_setup(id, password_hash), record_failure(id, failed_logins, locked_until),
  reset_failures(id), list_all(), get_setup_hash(), set_setup_hash(hash), clear_setup_hash()
uow.sessions: create(token_hash, account_id, now, expires_at), get(token_hash), touch(token_hash, now, expires_at),
  delete(token_hash), delete_for_account(account_id)
"""
from datetime import datetime
from typing import Protocol


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password_hash: str, password: str) -> bool: ...


class SessionTokens(Protocol):
    def new_token(self) -> str: ...
    def digest(self, token: str) -> str: ...


class SetupCodeSource(Protocol):
    def new_code(self) -> str: ...


class Clock(Protocol):
    def now(self) -> datetime: ...
