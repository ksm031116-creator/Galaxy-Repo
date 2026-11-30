"""계정 일의 순서: 최초 설정, 가입, 승인, 로그인, 로그인 상태 (FR50~FR55, 설계 §5.6, §10.2)."""
from collections.abc import Callable
from dataclasses import dataclass

from app.application.accounts.context import MODE_ACCOUNTS
from app.application.audit.writer import Actor, record
from app.application.documents.views import iso
from app.application.errors import AppError
from app.application.ports.accounts import Clock, PasswordHasher, SessionTokens, SetupCodeSource
from app.domain import accounts as rules
from app.domain import permissions, setup_code


@dataclass(frozen=True)
class LoginResult:
    token: str
    user: dict


def _user(row: dict) -> dict:
    return {"id": row["id"], "login_id": row["login_id"], "role": row["role"]}


def _actor(row: dict) -> Actor:
    return Actor(kind="user", account_id=row["id"], login_id=row["login_id"], role=row["role"])


def _target(row: dict) -> dict:
    return {"id": row["id"], "title": row["login_id"]}


class AccountService:
    def __init__(self, uow_factory: Callable, hasher: PasswordHasher, tokens: SessionTokens, clock: Clock,
                 code_source: SetupCodeSource, mode: str) -> None:
        self._uow = uow_factory
        self._hasher = hasher
        self._tokens = tokens
        self._clock = clock
        self._codes = code_source
        self._mode = mode
        self._dummy_hash: str | None = None

    # ---- 상태 ----
    @property
    def mode(self) -> str:
        return self._mode

    def session_view(self, actor: Actor | None) -> dict:
        """GET /api/session 본문. actor 는 이 요청의 로그인 계정(없으면 None)."""
        setup_required, owner_id = False, None
        if self._mode == MODE_ACCOUNTS:
            with self._uow() as uow:
                owner = uow.accounts.get_owner()
            if owner and owner["status"] == "setup_pending":
                setup_required, owner_id = True, owner["login_id"]
        body = {"mode": self._mode, "setup_required": setup_required, "user": None}
        if setup_required:
            body["setup_owner_login_id"] = owner_id
        if actor is not None and actor.account_id is not None:
            body["user"] = {"id": actor.account_id, "login_id": actor.login_id, "role": actor.role or "owner"}
        return body

    # ---- 최초 설정 ----
    def announce_setup_code(self) -> str | None:
        """api 가 켜질 때 부른다. 설정이 필요하면 새 코드를 만들고 지문만 저장한 뒤 코드를 돌려준다(출력은 바깥이 한다)."""
        if self._mode != MODE_ACCOUNTS:
            return None
        with self._uow() as uow:
            owner = uow.accounts.get_owner()
            if not owner or owner["status"] != "setup_pending":
                uow.accounts.clear_setup_hash()
                return None
            code = setup_code.format_code(self._codes.new_code())
            uow.accounts.set_setup_hash(setup_code.hash_code(code))
            return code

    def complete_setup(self, code: str, password: str) -> LoginResult:
        self._require_accounts_mode("setup.bad_code")
        with self._uow() as uow:
            owner = uow.accounts.get_owner(for_update=True)
            stored = uow.accounts.get_setup_hash()
            if not owner or owner["status"] != "setup_pending" or not setup_code.matches(code, stored):
                raise AppError("setup.bad_code")
            problem = rules.validate_password(password)
            if problem:
                raise AppError(problem)
            now = self._clock.now()
            uow.accounts.complete_owner_setup(owner["id"], self._hasher.hash(password))
            uow.accounts.clear_setup_hash()
            owner = uow.accounts.get(owner["id"])
            record(uow, _actor(owner), "account.setup_completed", _target(owner), target_type="account")
            token = self._open_session(uow, owner["id"], now)
            return LoginResult(token, _user(owner))

    # ---- 가입과 승인 ----
    def register(self, login_id: str, password: str) -> None:
        self._require_accounts_mode("auth.mode_disabled")
        login_id = rules.normalize_login_id(login_id)
        if not rules.is_valid_login_id(login_id):
            raise AppError("auth.login_id_invalid")
        problem = rules.validate_password(password)
        if problem:
            raise AppError(problem)
        pw_hash = self._hasher.hash(password)
        with self._uow() as uow:
            existing = uow.accounts.find_by_login(login_id, for_update=True)
            if existing is not None and existing["status"] != "rejected":
                raise AppError("auth.id_taken")  # 삭제된 ID와 소유자 ID도 여기서 막힌다
            if rules.pending_limit_reached(uow.accounts.count_pending()):
                raise AppError("auth.too_many_requests")
            if existing is not None:  # 거절된 ID: 같은 줄을 다시 대기로
                uow.accounts.reset_to_pending(existing["id"], pw_hash)
                row = uow.accounts.get(existing["id"])
            else:
                new_id = uow.accounts.create_pending(login_id, pw_hash, self._clock.now())
                if new_id is None:
                    raise AppError("auth.id_taken")
                row = uow.accounts.get(new_id)
            record(uow, _actor(row), "account.requested", _target(row), target_type="account")

    def list_accounts(self, actor: Actor) -> dict:
        self._require(actor, "accounts.manage")
        with self._uow() as uow:
            rows = uow.accounts.list_all()
        return {"items": [{**_user(r), "status": r["status"], "created_at": iso(r["created_at"])} for r in rows]}

    def approve(self, actor: Actor, account_id: int) -> None:
        self._decide(actor, account_id, "approved", {"pending", "rejected"}, "account.approved")

    def reject(self, actor: Actor, account_id: int) -> None:
        self._decide(actor, account_id, "rejected", {"pending", "approved"}, "account.rejected")

    def _decide(self, actor: Actor, account_id: int, new_status: str, allowed_from: set, action: str) -> None:
        self._require(actor, "accounts.manage")
        with self._uow() as uow:
            row = uow.accounts.get(account_id, for_update=True)
            if row is None:
                raise AppError("account.not_found")
            if row["role"] == "owner":
                raise AppError("auth.forbidden")
            if row["status"] not in allowed_from:
                raise AppError("account.invalid_state", {"status": row["status"]})
            uow.accounts.set_status(account_id, new_status)
            if new_status != "approved":
                uow.sessions.delete_for_account(account_id)
            record(uow, actor, action, _target(row), target_type="account")

    # ---- 로그인 ----
    def login(self, login_id: str, password: str) -> LoginResult:
        self._require_accounts_mode("auth.mode_disabled")
        failure: AppError | None = None
        result: LoginResult | None = None
        with self._uow() as uow:
            row = uow.accounts.find_by_login(rules.normalize_login_id(login_id), for_update=True)
            now = self._clock.now()
            if row is None:
                self._hasher.verify(self._dummy(), password or "")  # 시간으로 ID 존재를 짐작하지 못하게
                failure = AppError("auth.bad_credentials")
            elif (wait := rules.retry_after_seconds(row["locked_until"], now)) > 0:
                failure = AppError("auth.locked", {"retry_after_seconds": wait, "delay": row["role"] == "owner"})
            elif not row["password_hash"] or not self._hasher.verify(row["password_hash"], password or ""):
                out = rules.on_login_failure(row["role"], row["failed_logins"], now)
                uow.accounts.record_failure(row["id"], out.failed_logins, out.locked_until)
                if out.locked_now:
                    record(uow, _actor(row), "account.login_locked", _target(row), {"minutes": 5},
                           target_type="account")
                    failure = AppError("auth.locked", {"retry_after_seconds": rules.retry_after_seconds(
                        out.locked_until, now), "delay": False})
                else:
                    failure = AppError("auth.bad_credentials")
            elif row["status"] == "pending":
                failure = AppError("auth.pending")
            elif row["status"] == "rejected":
                failure = AppError("auth.rejected")
            elif row["status"] != "approved":
                failure = AppError("auth.bad_credentials")
            else:
                uow.accounts.reset_failures(row["id"])
                result = LoginResult(self._open_session(uow, row["id"], now), _user(row))
        if failure is not None:  # 실패 횟수는 저장한 뒤에 알린다
            raise failure
        return result

    def logout(self, actor: Actor | None) -> None:
        if actor is None or actor.account_id is None:
            return
        with self._uow() as uow:
            uow.sessions.delete_for_account(actor.account_id)

    def resolve_session(self, token: str | None) -> Actor | None:
        """쿠키 값으로 로그인한 계정을 찾는다. 쓸 때마다 만료를 24시간 뒤로 민다."""
        if not token:
            return None
        digest = self._tokens.digest(token)
        now = self._clock.now()
        with self._uow() as uow:
            row = uow.sessions.get(digest)
            if row is None:
                return None
            if not rules.session_alive(row["expires_at"], now):
                uow.sessions.delete(digest)
                return None
            if row["status"] != "approved":
                uow.sessions.delete(digest)
                return None
            uow.sessions.touch(digest, now, rules.session_expiry(now))
            return Actor(kind="user", account_id=row["account_id"], login_id=row["login_id"], role=row["role"])

    # ---- 안쪽 도구 ----
    def _open_session(self, uow, account_id: int, now) -> str:
        token = self._tokens.new_token()
        uow.sessions.create(self._tokens.digest(token), account_id, now, rules.session_expiry(now))
        return token

    def _dummy(self) -> str:
        if self._dummy_hash is None:
            self._dummy_hash = self._hasher.hash("not-a-real-password")
        return self._dummy_hash

    def _require_accounts_mode(self, code: str) -> None:
        if self._mode != MODE_ACCOUNTS:
            raise AppError(code)

    @staticmethod
    def _require(actor: Actor, action: str) -> None:
        if not permissions.can(actor.role, action):
            raise AppError("auth.forbidden")
