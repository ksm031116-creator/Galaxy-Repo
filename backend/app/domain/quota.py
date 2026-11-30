"""AI 토큰 한도 규칙 (PRD AI03~AI07, 설계 §10.5). 표준 라이브러리만 쓴다.

결정 사항:
- 하루는 한국 시간(UTC+9, 서머타임 없음) 자정에 바뀐다. 한 주는 월요일 00:00(한국 시간)에 시작한다.
- 세는 토큰 = 보낸 글 + 받은 글(`AiUsage.counted_tokens`). 팀원 합계는 팀원(role=member)의 사용량만 더한다. 소유자 것은 뺀다.
- 한도에 "딱 닿으면"(사용량 == 한도) 막는다. 한도 -1 까지는 허용한다. 소유자는 어떤 경우에도 막지 않는다.
- 요청 한 번의 예상 크기는 글자 수 / CHARS_PER_TOKEN 으로 어림한다(한국어 위주라 글자 두 개를 토큰 하나로 센다. 넉넉하게 잡은 값).
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), "Asia/Seoul")
CHARS_PER_TOKEN = 2

REASON_QUOTA = "ai.quota"
REASON_MEMBER_DISABLED = "ai.member_disabled"

KEY_MEMBER_AI_ENABLED = "member_ai_enabled"
KEY_MEMBER_DAILY = "member_daily_tokens"
KEY_TEAM_DAILY = "team_daily_tokens"
KEY_PER_REQUEST = "per_request_tokens"
SETTING_KEYS = (KEY_MEMBER_AI_ENABLED, KEY_MEMBER_DAILY, KEY_TEAM_DAILY, KEY_PER_REQUEST)


class InvalidQuotaSettings(ValueError):
    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


@dataclass(frozen=True)
class QuotaSettings:
    member_ai_enabled: bool = True
    member_daily_tokens: int = 150_000
    team_daily_tokens: int = 400_000
    per_request_tokens: int = 40_000

    def as_dict(self) -> dict:
        return {
            KEY_MEMBER_AI_ENABLED: self.member_ai_enabled,
            KEY_MEMBER_DAILY: self.member_daily_tokens,
            KEY_TEAM_DAILY: self.team_daily_tokens,
            KEY_PER_REQUEST: self.per_request_tokens,
        }


DEFAULTS = QuotaSettings()


def _positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def settings_from_stored(stored: Mapping[str, object]) -> QuotaSettings:
    """저장된 값(없거나 이상하면 기본값)으로 설정을 만든다. 읽을 때는 검사로 막지 않는다."""
    d = DEFAULTS
    enabled = stored.get(KEY_MEMBER_AI_ENABLED)
    return QuotaSettings(
        enabled if isinstance(enabled, bool) else d.member_ai_enabled,
        stored[KEY_MEMBER_DAILY] if _positive_int(stored.get(KEY_MEMBER_DAILY)) else d.member_daily_tokens,
        stored[KEY_TEAM_DAILY] if _positive_int(stored.get(KEY_TEAM_DAILY)) else d.team_daily_tokens,
        stored[KEY_PER_REQUEST] if _positive_int(stored.get(KEY_PER_REQUEST)) else d.per_request_tokens,
    )


def apply_patch(current: QuotaSettings, patch: Mapping[str, object]) -> QuotaSettings:
    """바꿀 것만 담은 요청을 검사해 새 설정을 만든다. 틀리면 InvalidQuotaSettings(문제가 된 칸 이름)."""
    if not isinstance(patch, Mapping):
        raise InvalidQuotaSettings("body")
    for key in patch:
        if key not in SETTING_KEYS:
            raise InvalidQuotaSettings(str(key))
    merged = current
    for key, value in patch.items():
        if key == KEY_MEMBER_AI_ENABLED:
            if not isinstance(value, bool):
                raise InvalidQuotaSettings(key)
        elif not _positive_int(value):
            raise InvalidQuotaSettings(key)
        merged = replace(merged, **{key: value})
    if merged.per_request_tokens > merged.member_daily_tokens:
        raise InvalidQuotaSettings(KEY_PER_REQUEST if KEY_PER_REQUEST in patch else KEY_MEMBER_DAILY)
    if merged.member_daily_tokens > merged.team_daily_tokens:
        raise InvalidQuotaSettings(KEY_MEMBER_DAILY if KEY_MEMBER_DAILY in patch else KEY_TEAM_DAILY)
    return merged


# --- 한국 시간의 하루와 한 주 ---

def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("naive datetime")
    return value


def day_start(now: datetime) -> datetime:
    """now가 속한 한국 시간 하루의 시작(UTC로 돌려준다)."""
    local = _aware(now).astimezone(KST)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def next_reset(now: datetime) -> datetime:
    """다음 한국 시간 자정(UTC)."""
    return day_start(now) + timedelta(days=1)


def week_start(now: datetime) -> datetime:
    local = _aware(now).astimezone(KST)
    monday = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return monday.astimezone(timezone.utc)


# --- 허용 판단 ---

@dataclass(frozen=True)
class QuotaDecision:
    allowed: bool
    reason: str | None = None  # REASON_*


ALLOWED = QuotaDecision(True)


def decide(role: str | None, settings: QuotaSettings, used_today: int, team_used_today: int) -> QuotaDecision:
    """AI를 부르기 전에 본다. used_today: 이 사람의 오늘 사용량, team_used_today: 팀원 전체의 오늘 합계."""
    if role == "owner":
        return ALLOWED
    if not settings.member_ai_enabled:
        return QuotaDecision(False, REASON_MEMBER_DISABLED)
    if used_today >= settings.member_daily_tokens or team_used_today >= settings.team_daily_tokens:
        return QuotaDecision(False, REASON_QUOTA)
    return ALLOWED


def remaining(settings: QuotaSettings, used_today: int) -> int:
    return max(0, settings.member_daily_tokens - used_today)


# --- 요청 한 번의 크기 ---

def estimate_tokens(chars: int) -> int:
    return math.ceil(max(chars, 0) / CHARS_PER_TOKEN)


def input_chars_budget(per_request_tokens: int, reserved_chars: int) -> int:
    """요청 한 번에 보낼 수 있는 글자 수에서 지시문 등 고정 부분(reserved_chars)을 뺀 값(0 이상)."""
    return max(0, per_request_tokens * CHARS_PER_TOKEN - max(reserved_chars, 0))
