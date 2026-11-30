"""FR51·FR53 계정 규칙: ID, 비밀번호, 잠금, 소유자 지연, 로그인 상태 만료."""
from datetime import datetime, timedelta, timezone

import pytest

from app.domain import accounts as a

T0 = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("login_id", ["kim", "Kim_01", "a.b-c", "x" * 32, "abc"])
def test_valid_login_ids(login_id):
    assert a.is_valid_login_id(login_id)


@pytest.mark.parametrize("login_id", ["", "ab", "x" * 33, "김철수", "a b", "a@b", "-abc", ".abc", "a/b", "abc\n"])
def test_invalid_login_ids(login_id):
    assert not a.is_valid_login_id(login_id)


def test_normalize_trims_spaces_only():
    assert a.normalize_login_id("  Kim  ") == "Kim"


def test_login_id_comparison_ignores_case():
    assert a.same_login_id("Kim", "kIM") and not a.same_login_id("kim", "kim2")


def test_password_rules():
    assert a.validate_password("12345678") is None
    assert a.validate_password("1234567") == "password.too_short"
    assert a.validate_password("") == "password.too_short"
    assert a.validate_password("x" * 128) is None
    assert a.validate_password("x" * 129) == "password.too_long"
    assert a.validate_password("가나다라마바사아") is None  # 글자 수로 센다


def test_member_locks_on_fifth_consecutive_failure_for_five_minutes():
    for before in range(0, 4):
        out = a.on_login_failure("member", before, T0)
        assert out.failed_logins == before + 1 and out.locked_until is None and not out.locked_now
    out = a.on_login_failure("member", 4, T0)
    assert out.locked_now and out.locked_until == T0 + timedelta(minutes=5)
    assert out.failed_logins == 0  # 잠금이 걸리면 세기를 새로 시작한다


def test_owner_is_never_locked_but_delay_grows_to_30_seconds():
    delays = []
    for before in range(0, 8):
        out = a.on_login_failure("owner", before, T0)
        assert not out.locked_now and out.failed_logins == before + 1
        delays.append((out.locked_until - T0).total_seconds())
    assert delays == sorted(delays) and delays[0] >= 1 and max(delays) == 30
    assert delays[-1] == 30  # 상한


def test_retry_after_rounds_up_and_is_zero_when_free():
    assert a.retry_after_seconds(None, T0) == 0
    assert a.retry_after_seconds(T0 - timedelta(seconds=1), T0) == 0
    assert a.retry_after_seconds(T0 + timedelta(seconds=1.2), T0) == 2
    assert a.retry_after_seconds(T0 + timedelta(minutes=5), T0) == 300


def test_session_expires_24_hours_after_last_use():
    exp = a.session_expiry(T0)
    assert exp == T0 + timedelta(hours=24)
    assert a.session_alive(exp, exp - timedelta(seconds=1))
    assert not a.session_alive(exp, exp)  # 경계: 딱 24시간이면 끝
    assert not a.session_alive(exp, exp + timedelta(hours=1))


def test_pending_cap_is_twenty():
    assert not a.pending_limit_reached(19) and a.pending_limit_reached(20) and a.pending_limit_reached(21)
