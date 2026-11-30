"""AI 줄 작업을 넣고 읽고 미루는 포트. `with uow:` 안에서 `uow.ai_jobs`로 꺼낸다.

작업 꺼내기·끝내기(JobQueue)는 다른 작업 줄의 것이다. 이 포트는 그와 겹치지 않는 일만 한다:
reindex·answer·category_review 넣기, /api/jobs/{id}용 읽기, AI 실패 때 미루기(§6.4), 답 저장.
미룬 작업을 다시 queued로 되돌리는 일은 JobQueue.release_due_waiting(변환 줄 예약 일) 하나만 한다.
"""
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

PRIORITY_ANSWER = 100
PRIORITY_REVIEW = 10
PRIORITY_REINDEX = 0


@dataclass(frozen=True)
class JobView:
    id: int
    kind: str
    lane: str
    status: str
    attempts: int
    payload: Mapping = field(default_factory=dict)
    result: object = None
    last_error: str | None = None
    requested_by: int | None = None
    document_id: int | None = None


class AiJobStore(Protocol):
    def enqueue(self, kind: str, lane: str, payload: Mapping, *, priority: int = 0,
                requested_by: int | None = None, document_id: int | None = None) -> int: ...
    def get(self, job_id: int) -> JobView | None: ...
    def has_pending(self, kind: str) -> bool:
        """queued, running, waiting_quota 인 그 종류의 작업이 있는가."""
        ...
    def set_result(self, job_id: int, result: Mapping) -> None: ...
    def defer(self, job_id: int, run_after: datetime, *, waiting_quota: bool, uncount_attempt: bool,
              last_error: str | None, payload_patch: Mapping | None = None) -> None: ...
    def fail(self, job_id: int, last_error: str) -> None: ...
    def owner_account_id(self) -> int | None: ...
    def release_waiting_due(self, now: datetime) -> int:
        """waiting_quota 인 AI 작업 중 run_after가 now 이전인 것을 queued로 되돌린다(AI05의 자정 뒤 재시도)."""
        ...
    def release_waiting_for(self, reasons: tuple[str, ...]) -> int:
        """last_error가 그 코드로 시작하는 waiting_quota 작업을 바로 queued로 되돌린다(팀원 AI를 다시 켰을 때 등)."""
        ...
