"""AI 토큰 한도 규칙 (AI03~AI07)."""
from datetime import UTC, datetime, timedelta

import pytest

from app.domain import quota
from app.domain.quota import InvalidQuotaSettings, QuotaSettings

S = QuotaSettings()


def test_defaults_match_the_prd():
    assert S.as_dict() == {"member_ai_enabled": True, "member_daily_tokens": 150000,
                           "team_daily_tokens": 400000, "per_request_tokens": 40000}


def test_stored_values_fall_back_to_defaults_when_broken():
    got = quota.settings_from_stored({"member_daily_tokens": -5, "team_daily_tokens": "x", "member_ai_enabled": 1})
    assert got == S
    assert quota.settings_from_stored({"member_daily_tokens": 100}).member_daily_tokens == 100


# --- decide: 경계 ---

def test_member_one_below_the_limit_is_allowed_exactly_at_it_is_not():
    assert quota.decide("member", S, 149_999, 0).allowed
    at = quota.decide("member", S, 150_000, 0)
    assert not at.allowed and at.reason == "ai.quota"
    assert quota.decide("member", S, 150_001, 0).reason == "ai.quota"


def test_team_limit_reached_by_other_members_blocks_a_member_with_room():
    assert quota.decide("member", S, 10, 399_999).allowed
    assert quota.decide("member", S, 10, 400_000).reason == "ai.quota"


def test_switch_off_blocks_members_even_with_room_and_on_again_allows():
    off = QuotaSettings(member_ai_enabled=False)
    assert quota.decide("member", off, 0, 0).reason == "ai.member_disabled"
    assert quota.decide("member", off, 999_999, 0).reason == "ai.member_disabled"  # 꺼짐이 먼저
    assert quota.decide("member", S, 0, 0).allowed


def test_owner_is_never_limited():
    off = QuotaSettings(member_ai_enabled=False)
    assert quota.decide("owner", off, 10**9, 10**9).allowed


def test_remaining_never_negative():
    assert quota.remaining(S, 42_000) == 108_000
    assert quota.remaining(S, 200_000) == 0


# --- 한국 시간 ---

def test_day_boundary_is_midnight_korea_time():
    before = datetime(2026, 11, 30, 14, 59, 59, tzinfo=UTC)  # 23:59:59 KST
    after = datetime(2026, 11, 30, 15, 0, 0, tzinfo=UTC)  # 00:00:00 KST 다음 날
    assert quota.day_start(before) == datetime(2026, 11, 29, 15, 0, tzinfo=UTC)
    assert quota.day_start(after) == datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
    assert quota.next_reset(before) == after
    assert quota.next_reset(after) == after + timedelta(days=1)


def test_week_starts_on_monday_korea_time():
    wed = datetime(2026, 12, 2, 3, 0, tzinfo=UTC)  # 수요일 12:00 KST
    assert quota.week_start(wed) == datetime(2026, 11, 29, 15, 0, tzinfo=UTC)  # 월요일 11/30 00:00 KST
    mon_early = datetime(2026, 11, 29, 16, 0, tzinfo=UTC)  # 월요일 01:00 KST
    assert quota.week_start(mon_early) == datetime(2026, 11, 29, 15, 0, tzinfo=UTC)
    sun_late = datetime(2026, 11, 29, 14, 0, tzinfo=UTC)  # 일요일 23:00 KST
    assert quota.week_start(sun_late) == datetime(2026, 11, 22, 15, 0, tzinfo=UTC)


def test_naive_datetime_is_rejected():
    with pytest.raises(ValueError):
        quota.day_start(datetime(2026, 11, 30, 0, 0))


# --- 설정 검사 ---

def test_patch_changes_only_what_is_sent():
    got = quota.apply_patch(S, {"member_ai_enabled": False})
    assert got == QuotaSettings(member_ai_enabled=False)


@pytest.mark.parametrize("patch,field", [
    ({"member_daily_tokens": 0}, "member_daily_tokens"),
    ({"member_daily_tokens": -1}, "member_daily_tokens"),
    ({"member_daily_tokens": "5"}, "member_daily_tokens"),
    ({"member_daily_tokens": True}, "member_daily_tokens"),
    ({"member_daily_tokens": 1.5}, "member_daily_tokens"),
    ({"member_ai_enabled": "yes"}, "member_ai_enabled"),
    ({"per_request_tokens": 150_001}, "per_request_tokens"),
    ({"member_daily_tokens": 30_000}, "member_daily_tokens"),  # 한 번 한도(40000)보다 작다
    ({"team_daily_tokens": 100_000}, "team_daily_tokens"),  # 팀원 하루(150000)보다 작다
    ({"nope": 1}, "nope"),
])
def test_invalid_patches_name_the_offending_field(patch, field):
    with pytest.raises(InvalidQuotaSettings) as exc:
        quota.apply_patch(S, patch)
    assert exc.value.field == field


def test_ordering_boundaries_are_allowed():
    got = quota.apply_patch(S, {"per_request_tokens": 150_000})
    assert got.per_request_tokens == 150_000
    got = quota.apply_patch(S, {"team_daily_tokens": 150_000})
    assert got.team_daily_tokens == 150_000


# --- 요청 크기 ---

def test_estimate_and_budget():
    assert quota.estimate_tokens(0) == 0
    assert quota.estimate_tokens(3) == 2
    assert quota.input_chars_budget(40_000, 1_000) == 79_000
    assert quota.input_chars_budget(100, 1_000_000) == 0
