"""토큰 한도 서비스 (AI03~AI07, 설계 §10.5): 한도 확인, 사용량 보기, 설정 보기·바꾸기.

- `check`·`per_request_limit`은 AI 줄 일의 순서가 AI를 부르기 전에 쓴다(`uow`는 이미 열린 묶음).
- 설정은 app_settings의 네 키(`member_ai_enabled`, `member_daily_tokens`, `team_daily_tokens`, `per_request_tokens`).
  없으면 기본값이다. 바꾸면 `settings.changed` 로그에 바꾸기 전·후 값을 남기고, 한도 때문에 기다리던 작업을 바로 풀어 준다
  (풀려도 아직 막혀 있으면 다시 기다리고 횟수에는 세지 않는다).
- 시계는 생성자로 받는다(자정 넘김 시험).
"""
from collections.abc import Callable
from datetime import datetime

from app.application.audit.writer import Actor, record
from app.application.errors import AppError
from app.domain import quota
from app.domain.permissions import can
from app.domain.quota import QuotaDecision, QuotaSettings

RELEASE_REASONS = (quota.REASON_QUOTA, quota.REASON_MEMBER_DISABLED)


class QuotaService:
    def __init__(self, uow_factory: Callable[[], object], clock: Callable[[], datetime]) -> None:
        self._uow = uow_factory
        self._clock = clock

    # --- AI 줄이 쓰는 것 ---

    def settings_in(self, uow) -> QuotaSettings:
        store = uow.analysis_store
        return quota.settings_from_stored({k: store.get_setting(k) for k in quota.SETTING_KEYS})

    def check(self, uow, account_id: int | None) -> QuotaDecision:
        role = uow.usage.account_role(account_id)
        if role == "owner":
            return quota.ALLOWED
        now = self._clock()
        start, end = quota.day_start(now), quota.next_reset(now)
        used = uow.usage.used_by_account(account_id, start, end) if account_id is not None else 0
        return quota.decide(role, self.settings_in(uow), used, uow.usage.used_by_members(start, end))

    def per_request_limit(self, uow, account_id: int | None) -> int | None:
        """요청 한 번의 토큰 한도. 소유자는 없다(None)."""
        if uow.usage.account_role(account_id) == "owner":
            return None
        return self.settings_in(uow).per_request_tokens

    def next_reset(self) -> datetime:
        return quota.next_reset(self._clock())

    # --- 화면 위쪽 안내(GET /api/status)가 쓰는 것 ---

    def block_reason(self, actor: Actor | None) -> str | None:
        """팀원이 지금 AI를 못 쓰는 이유 코드. 쓸 수 있거나 소유자면 None."""
        if actor is None or actor.role != "member":
            return None
        with self._uow() as uow:
            return self.check(uow, actor.account_id).reason

    # --- 사용량 (GET /api/usage) ---

    def usage_report(self, actor: Actor) -> dict:
        now = self._clock()
        start, end, week = quota.day_start(now), quota.next_reset(now), quota.week_start(now)
        with self._uow() as uow:
            settings = self.settings_in(uow)
            owner = actor.role == "owner"
            if owner:
                me = {"used_today": uow.usage.used_by_account(actor.account_id, start, end) if actor.account_id else 0,
                      "limit_per_day": None, "remaining": None, "unlimited": True}
                rows = uow.usage.by_account(start, week, end)
                team = {"used_today": uow.usage.used_by_members(start, end), "limit_per_day": settings.team_daily_tokens}
                by_account = [{"account": {"id": r.account_id, "login_id": r.login_id, "role": r.role},
                               "used_today": r.used_today, "used_week": r.used_week} for r in rows]
                return {"me": me, "team": team, "by_account": by_account}
            used = uow.usage.used_by_account(actor.account_id, start, end) if actor.account_id else 0
            me = {"used_today": used, "limit_per_day": settings.member_daily_tokens,
                  "remaining": quota.remaining(settings, used), "unlimited": False}
            return {"me": me, "team": None, "by_account": None}

    # --- 설정 (GET·PATCH /api/admin/settings, 소유자만) ---

    def get_settings(self, actor: Actor) -> dict:
        self._require_owner(actor)
        with self._uow() as uow:
            return self.settings_in(uow).as_dict()

    def patch_settings(self, actor: Actor, patch: object) -> dict:
        self._require_owner(actor)
        with self._uow() as uow:
            before = self.settings_in(uow)
            try:
                after = quota.apply_patch(before, patch)
            except quota.InvalidQuotaSettings as exc:
                raise AppError("input.invalid", {"field": exc.field}) from None
            if after != before:
                store = uow.analysis_store
                for key, value in after.as_dict().items():
                    if value != before.as_dict()[key]:
                        store.set_setting(key, value)
                record(uow, actor, "settings.changed", None,
                       {"before": before.as_dict(), "after": after.as_dict()})
                uow.ai_jobs.release_waiting_for(RELEASE_REASONS)
            return after.as_dict()

    @staticmethod
    def _require_owner(actor: Actor) -> None:
        if not can(actor.role, "settings.manage"):
            raise AppError("auth.forbidden")
