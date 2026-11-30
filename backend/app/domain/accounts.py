"""계정 규칙(FR51, FR53, 설계 §10.2). 바깥 라이브러리 없이 값만 다룬다."""
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

_LOGIN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{2,31}")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_PENDING_REQUESTS = 20
MEMBER_MAX_FAILURES = 5
MEMBER_LOCK = timedelta(minutes=5)
OWNER_MAX_DELAY_SECONDS = 30
SESSION_TTL = timedelta(hours=24)


def normalize_login_id(raw: str) -> str:
    return (raw or "").strip()


def is_valid_login_id(login_id: str) -> bool:
    return _LOGIN_ID.fullmatch(login_id or "") is not None


def same_login_id(a: str, b: str) -> bool:
    return (a or "").casefold() == (b or "").casefold()


def validate_password(password: str) -> str | None:
    """문제가 있으면 오류 코드, 없으면 None."""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return "password.too_short"
    if len(password) > MAX_PASSWORD_LENGTH:
        return "password.too_long"
    return None


def pending_limit_reached(pending_count: int) -> bool:
    return pending_count >= MAX_PENDING_REQUESTS


@dataclass(frozen=True)
class FailureOutcome:
    failed_logins: int
    locked_until: datetime | None
    locked_now: bool  # 이번 실패로 팀원 잠금이 새로 걸렸다


def on_login_failure(role: str, failed_before: int, now: datetime) -> FailureOutcome:
    """팀원은 연속 5번 틀리면 5분 잠금. 소유자는 잠그지 않고 기다리는 시간만 늘린다(최대 30초)."""
    failed = failed_before + 1
    if role == "owner":
        delay = min(OWNER_MAX_DELAY_SECONDS, 2 ** min(failed, 10))
        return FailureOutcome(failed, now + timedelta(seconds=delay), False)
    if failed >= MEMBER_MAX_FAILURES:
        return FailureOutcome(0, now + MEMBER_LOCK, True)
    return FailureOutcome(failed, None, False)


def retry_after_seconds(locked_until: datetime | None, now: datetime) -> int:
    if locked_until is None or locked_until <= now:
        return 0
    return math.ceil((locked_until - now).total_seconds())


def session_expiry(last_used: datetime) -> datetime:
    return last_used + SESSION_TTL


def session_alive(expires_at: datetime, now: datetime) -> bool:
    return now < expires_at
