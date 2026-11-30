"""AI 사용량 읽기 포트 (AI03). `with uow:` 안에서 `uow.usage`로 꺼낸다. 쓰기는 AnalysisStore.record_usage가 한다.

구간은 [start, end) 이고 시각은 UTC다. 토큰은 `counted_tokens`(보낸 글 + 받은 글)로 센다.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class AccountUsage:
    account_id: int
    login_id: str
    role: str
    used_today: int
    used_week: int


class UsageStore(Protocol):
    def account_role(self, account_id: int | None) -> str | None: ...
    def used_by_account(self, account_id: int, start: datetime, end: datetime) -> int: ...
    def used_by_members(self, start: datetime, end: datetime) -> int:
        """팀원(role=member) 전체의 합계. 소유자 사용량은 뺀다."""
        ...
    def by_account(self, day_start: datetime, week_start: datetime, end: datetime) -> list[AccountUsage]:
        """소유자와 사용 중(approved·suspended)인 계정, 그리고 이번 주에 쓴 계정 모두."""
        ...
