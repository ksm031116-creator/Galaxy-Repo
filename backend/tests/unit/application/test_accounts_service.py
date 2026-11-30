"""FR50~FR55 계정 일의 순서: 최초 설정, 가입, 승인, 로그인·잠금, 로그인 상태."""
import pytest

from app.application.accounts.service import AccountService
from app.application.audit.writer import Actor
from app.application.errors import AppError
from tests.unit.accounts_fakes import (
    AccountsUow, AccStore, FakeClock, FakeCodes, FakeHasher, FakeTokens,
)

OWNER = Actor(kind="user", account_id=1, login_id="owner", role="owner")


class Env:
    def __init__(self, owner_status="setup_pending", mode="accounts"):
        self.store = AccStore(owner_status)
        self.clock = FakeClock()
        self.hasher = FakeHasher()
        self.svc = AccountService(lambda: AccountsUow(self.store), self.hasher, FakeTokens(), self.clock,
                                  FakeCodes(), mode)

    def codes(self):
        return self.store

    def audit_actions(self):
        return [a["action"] for a in self.store.audit]

    def make_member(self, login="kim", password="password1", approve=True):
        self.svc.register(login, password)
        row = next(r for r in self.store.accounts.values() if r["login_id"] == login)
        if approve:
            self.svc.approve(OWNER, row["id"])
        return row["id"]

    def setup_owner(self, password="ownerpass1"):
        code = self.svc.announce_setup_code()
        return self.svc.complete_setup(code, password)


@pytest.fixture
def env():
    return Env()


def code_of(exc):
    return exc.value.code


# ---- 최초 설정 (FR50) ----
def test_session_view_reports_setup_required_with_owner_id(env):
    v = env.svc.session_view(None)
    assert v == {"mode": "accounts", "setup_required": True, "user": None, "setup_owner_login_id": "owner"}


def test_announce_stores_only_the_hash_never_the_code(env):
    code = env.svc.announce_setup_code()
    assert code == "ABCD-EFGH-JKMN-PQRS"
    assert env.store.setup_hash and len(env.store.setup_hash) == 64 and "ABCD" not in env.store.setup_hash
    assert code not in repr(env.store.__dict__)


def test_no_code_when_not_in_accounts_mode_or_owner_already_set_up():
    assert Env(mode="single_owner").svc.announce_setup_code() is None
    done = Env(owner_status="approved")
    done.store.setup_hash = "stale"
    assert done.svc.announce_setup_code() is None and done.store.setup_hash is None


def test_setup_completes_the_same_owner_row_logs_in_and_audits(env):
    result = env.setup_owner()
    owner = env.store.accounts[1]
    assert len(env.store.accounts) == 1 and owner["status"] == "approved" and owner["password_hash"] == "h$ownerpass1"
    assert env.store.setup_hash is None
    assert result.user == {"id": 1, "login_id": "owner", "role": "owner"}
    assert env.svc.resolve_session(result.token).login_id == "owner"
    entry = env.store.audit[-1]
    assert entry["action"] == "account.setup_completed" and entry["actor_account_id"] == 1


def test_setup_with_wrong_code_fails_and_changes_nothing(env):
    env.svc.announce_setup_code()
    with pytest.raises(AppError) as e:
        env.svc.complete_setup("WRONG-CODE", "ownerpass1")
    assert code_of(e) == "setup.bad_code"
    assert env.store.accounts[1]["status"] == "setup_pending" and env.store.setup_hash


def test_setup_code_cannot_be_reused(env):
    code = env.svc.announce_setup_code()
    env.svc.complete_setup(code, "ownerpass1")
    with pytest.raises(AppError) as e:
        env.svc.complete_setup(code, "otherpass99")
    assert code_of(e) == "setup.bad_code" and env.store.accounts[1]["password_hash"] == "h$ownerpass1"


def test_setup_with_short_password_keeps_the_code_valid(env):
    code = env.svc.announce_setup_code()
    with pytest.raises(AppError) as e:
        env.svc.complete_setup(code, "short")
    assert code_of(e) == "password.too_short"
    assert env.svc.complete_setup(code, "longenough1").user["login_id"] == "owner"


def test_setup_without_any_code_issued_fails(env):
    with pytest.raises(AppError) as e:
        env.svc.complete_setup("", "ownerpass1")
    assert code_of(e) == "setup.bad_code"


def test_setup_is_unavailable_in_single_owner_mode():
    e = Env(mode="single_owner")
    with pytest.raises(AppError) as exc:
        e.svc.complete_setup("X", "ownerpass1")
    assert code_of(exc) == "setup.bad_code"


def test_a_second_owner_can_never_be_created(env):
    env.setup_owner()
    with pytest.raises(AppError) as e:
        env.svc.register("owner", "password1")
    assert code_of(e) == "auth.id_taken"
    assert sum(r["role"] == "owner" for r in env.store.accounts.values()) == 1


def test_session_view_after_setup(env):
    r = env.setup_owner()
    actor = env.svc.resolve_session(r.token)
    v = env.svc.session_view(actor)
    assert v["setup_required"] is False and "setup_owner_login_id" not in v
    assert v["user"] == {"id": 1, "login_id": "owner", "role": "owner"}


# ---- 가입 (FR51) ----
def test_register_creates_pending_member_and_audits(env):
    env.setup_owner()
    env.svc.register("kim", "password1")
    row = next(r for r in env.store.accounts.values() if r["login_id"] == "kim")
    assert row["status"] == "pending" and row["role"] == "member" and row["password_hash"] == "h$password1"
    e = env.store.audit[-1]
    assert e["action"] == "account.requested" and e["actor_login_id"] == "kim" and e["target_title"] == "kim"


@pytest.mark.parametrize("login", ["ab", "한글아이디", "has space", "x" * 40])
def test_register_rejects_bad_ids(env, login):
    with pytest.raises(AppError) as e:
        env.svc.register(login, "password1")
    assert code_of(e) == "auth.login_id_invalid"


def test_register_rejects_short_password(env):
    with pytest.raises(AppError) as e:
        env.svc.register("kim", "1234567")
    assert code_of(e) == "password.too_short"
    assert len(env.store.accounts) == 1


def test_register_taken_id_any_case_and_any_status(env):
    env.make_member("kim")
    for login in ("kim", "KIM", "owner"):
        with pytest.raises(AppError) as e:
            env.svc.register(login, "password1")
        assert code_of(e) == "auth.id_taken"


def test_deleted_ids_stay_taken(env):
    env.store.accounts[9] = dict(id=9, login_id="gone", role="member", status="deleted", password_hash=None,
                                 failed_logins=0, locked_until=None, created_at=env.clock.now())
    with pytest.raises(AppError) as e:
        env.svc.register("gone", "password1")
    assert code_of(e) == "auth.id_taken"


def test_twenty_first_pending_request_is_refused_but_twentieth_is_not(env):
    for i in range(20):
        env.svc.register(f"user{i:02d}", "password1")
    with pytest.raises(AppError) as e:
        env.svc.register("user20", "password1")
    assert code_of(e) == "auth.too_many_requests"
    pending = [r["id"] for r in env.store.accounts.values() if r["status"] == "pending"]
    env.svc.approve(OWNER, pending[0])  # 한 자리가 나면 다시 받는다
    env.svc.register("user20", "password1")


def test_register_unavailable_in_single_owner_mode():
    with pytest.raises(AppError) as e:
        Env(mode="single_owner").svc.register("kim", "password1")
    assert code_of(e) == "auth.mode_disabled"


def test_rejected_id_can_request_again_on_the_same_row(env):
    kim = env.make_member("kim", approve=False)
    env.svc.reject(OWNER, kim)
    n = len(env.store.accounts)
    env.svc.register("kim", "newpassword1")
    row = env.store.accounts[kim]
    assert len(env.store.accounts) == n and row["status"] == "pending" and row["password_hash"] == "h$newpassword1"


def test_rejected_re_request_still_counts_against_the_cap(env):
    kim = env.make_member("kim", approve=False)
    env.svc.reject(OWNER, kim)
    for i in range(20):
        env.svc.register(f"user{i:02d}", "password1")
    with pytest.raises(AppError) as e:
        env.svc.register("kim", "password1")
    assert code_of(e) == "auth.too_many_requests"


# ---- 승인과 거절 (FR52) ----
def test_approve_and_reject_audit_with_the_acting_owner(env):
    kim = env.make_member("kim", approve=False)
    env.svc.approve(OWNER, kim)
    assert env.store.accounts[kim]["status"] == "approved"
    a = env.store.audit[-1]
    assert (a["action"], a["actor_login_id"], a["target_title"]) == ("account.approved", "owner", "kim")
    env.svc.reject(OWNER, kim)
    assert env.store.accounts[kim]["status"] == "rejected" and env.store.audit[-1]["action"] == "account.rejected"


def test_member_cannot_use_admin_endpoints(env):
    kim = env.make_member("kim")
    lee = env.make_member("lee", approve=False)
    member = Actor(kind="user", account_id=kim, login_id="kim", role="member")
    for call in (lambda: env.svc.list_accounts(member), lambda: env.svc.approve(member, lee),
                lambda: env.svc.reject(member, lee)):
        with pytest.raises(AppError) as e:
            call()
        assert code_of(e) == "auth.forbidden"
    assert env.store.accounts[lee]["status"] == "pending"


def test_unknown_account_and_bad_transition_and_owner_target(env):
    kim = env.make_member("kim")
    for fn, target, code in ((env.svc.approve, 999, "account.not_found"), (env.svc.approve, kim, "account.invalid_state"),
                             (env.svc.reject, 1, "auth.forbidden")):
        with pytest.raises(AppError) as e:
            fn(OWNER, target)
        assert code_of(e) == code


def test_list_accounts_puts_pending_first(env):
    env.make_member("kim")
    env.make_member("lee", approve=False)
    items = env.svc.list_accounts(OWNER)["items"]
    assert [i["login_id"] for i in items] == ["lee", "owner", "kim"]
    assert set(items[0]) == {"id", "login_id", "role", "status", "created_at"} and items[0]["created_at"].endswith("Z")


def test_rejection_removes_all_sessions_of_that_account(env):
    env.setup_owner()
    kim = env.make_member("kim")
    t1 = env.svc.login("kim", "password1").token
    t2 = env.svc.login("kim", "password1").token
    env.svc.reject(OWNER, kim)
    assert env.svc.resolve_session(t1) is None and env.svc.resolve_session(t2) is None
    with pytest.raises(AppError) as e:
        env.svc.login("kim", "password1")
    assert code_of(e) == "auth.rejected"


# ---- 로그인 (FR53) ----
def test_login_distinct_errors(env):
    env.make_member("pend", approve=False)
    rej = env.make_member("rej", approve=False)
    env.svc.reject(OWNER, rej)
    env.make_member("okay")
    for login, pw, code in (("pend", "password1", "auth.pending"), ("rej", "password1", "auth.rejected"),
                            ("okay", "wrong-pass", "auth.bad_credentials"), ("nobody", "password1", "auth.bad_credentials")):
        with pytest.raises(AppError) as e:
            env.svc.login(login, pw)
        assert code_of(e) == code


def test_pending_status_is_not_revealed_without_the_password(env):
    env.make_member("pend", approve=False)
    with pytest.raises(AppError) as e:
        env.svc.login("pend", "wrongwrong")
    assert code_of(e) == "auth.bad_credentials"


def test_login_is_case_insensitive_for_id_and_unknown_id_still_hashes(env):
    env.make_member("Kim")
    assert env.svc.login("kim", "password1").user["login_id"] == "Kim"
    before = env.hasher.verify_calls
    with pytest.raises(AppError):
        env.svc.login("ghost", "password1")
    assert env.hasher.verify_calls == before + 1  # 없는 ID도 같은 일을 한다


def test_owner_before_setup_cannot_log_in(env):
    with pytest.raises(AppError) as e:
        env.svc.login("owner", "anything12")
    assert code_of(e) == "auth.bad_credentials"


def test_member_locked_after_five_failures_for_five_minutes(env):
    env.make_member("kim")
    for _ in range(4):
        with pytest.raises(AppError) as e:
            env.svc.login("kim", "bad-password")
        assert code_of(e) == "auth.bad_credentials"
    with pytest.raises(AppError) as e:
        env.svc.login("kim", "bad-password")  # 다섯 번째
    assert code_of(e) == "auth.locked" and e.value.detail["retry_after_seconds"] == 300
    assert env.store.audit[-1]["action"] == "account.login_locked" and env.store.audit[-1]["actor_login_id"] == "kim"
    env.clock.advance(minutes=4, seconds=59)
    with pytest.raises(AppError) as e:
        env.svc.login("kim", "password1")  # 맞는 비밀번호도 잠금 동안은 안 된다
    assert code_of(e) == "auth.locked" and e.value.detail["retry_after_seconds"] == 1
    env.clock.advance(seconds=1)
    assert env.svc.login("kim", "password1").user["login_id"] == "kim"  # 정확히 5분 뒤


def test_lock_is_written_to_the_log_only_once(env):
    env.make_member("kim")
    for _ in range(8):
        with pytest.raises(AppError):
            env.svc.login("kim", "bad-password")
    assert env.audit_actions().count("account.login_locked") == 1


def test_success_resets_the_failure_count(env):
    env.make_member("kim")
    for _ in range(4):
        with pytest.raises(AppError):
            env.svc.login("kim", "bad-password")
    env.svc.login("kim", "password1")
    for _ in range(4):
        with pytest.raises(AppError) as e:
            env.svc.login("kim", "bad-password")
        assert code_of(e) == "auth.bad_credentials"


def test_owner_is_never_locked_out_but_must_wait_longer_each_time(env):
    env.setup_owner()
    for _ in range(7):
        with pytest.raises(AppError) as e:
            env.svc.login("owner", "wrong-pass1")
        assert code_of(e) == "auth.bad_credentials"
        env.clock.advance(seconds=31)  # 기다린 뒤 다시 틀린다
    assert "account.login_locked" not in env.audit_actions()
    assert env.store.accounts[1]["failed_logins"] == 7
    assert env.svc.login("owner", "ownerpass1").user["role"] == "owner"


def test_owner_delay_blocks_attempts_inside_the_window_and_caps_at_30_seconds(env):
    env.setup_owner()
    seen = []
    for _ in range(6):
        with pytest.raises(AppError):
            env.svc.login("owner", "wrong-pass1")
        wait = (env.store.accounts[1]["locked_until"] - env.clock.now()).total_seconds()
        seen.append(wait)
        env.clock.advance(seconds=wait)
    assert seen == sorted(seen) and seen[0] > 0 and seen[-1] == 30
    with pytest.raises(AppError):
        env.svc.login("owner", "wrong-pass1")
    with pytest.raises(AppError) as e:
        env.svc.login("owner", "ownerpass1")  # 지연 중에는 맞는 비밀번호도 기다려야 한다
    assert e.value.code == "auth.locked" and e.value.detail["delay"] is True


# ---- 로그인 상태 ----
def test_session_slides_24_hours_from_last_use(env):
    env.make_member("kim")
    token = env.svc.login("kim", "password1").token
    env.clock.advance(hours=23)
    assert env.svc.resolve_session(token).login_id == "kim"  # 쓰면 24시간이 다시 시작된다
    env.clock.advance(hours=23)
    assert env.svc.resolve_session(token) is not None
    env.clock.advance(hours=24)
    assert env.svc.resolve_session(token) is None  # 만료
    assert env.store.sessions == {}


def test_only_the_token_hash_is_stored(env):
    env.make_member("kim")
    token = env.svc.login("kim", "password1").token
    assert token not in env.store.sessions and "d:" + token in env.store.sessions


def test_unknown_or_empty_token(env):
    assert env.svc.resolve_session(None) is None and env.svc.resolve_session("") is None
    assert env.svc.resolve_session("nope") is None


def test_logout_removes_every_session_of_the_account(env):
    kim = env.make_member("kim")
    a, b = env.svc.login("kim", "password1").token, env.svc.login("kim", "password1").token
    actor = env.svc.resolve_session(a)
    env.svc.logout(actor)
    assert env.svc.resolve_session(a) is None and env.svc.resolve_session(b) is None
    env.svc.logout(None)  # 로그인 안 한 채 불러도 오류 없음
    assert env.store.accounts[kim]["status"] == "approved"


def test_session_of_a_suspended_account_stops_working(env):
    kim = env.make_member("kim")
    token = env.svc.login("kim", "password1").token
    env.store.accounts[kim]["status"] = "suspended"
    assert env.svc.resolve_session(token) is None


def test_resolved_actor_carries_role(env):
    env.make_member("kim")
    actor = env.svc.resolve_session(env.svc.login("kim", "password1").token)
    assert (actor.kind, actor.role, actor.login_id) == ("user", "member", "kim")


def test_session_view_for_single_owner_mode():
    e = Env(mode="single_owner")
    v = e.svc.session_view(Actor(kind="user", account_id=1, login_id="owner", role="owner"))
    assert v == {"mode": "single_owner", "setup_required": False, "user": {"id": 1, "login_id": "owner", "role": "owner"}}
    assert e.svc.session_view(None)["user"] is None
