"""작업 줄 포트. 진짜 구현은 adapters/outbound/postgres/jobs.py (작업 표, 설계 §5.1)."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

LANES = ("ingest", "ai")

# 작업 종류(API_CONTRACT "작업 종류")
KIND_CONVERT = "convert"
KIND_FETCH = "fetch"
KIND_REINDEX = "reindex"
KIND_PURGE = "purge"
KIND_ANALYZE = "analyze"


@dataclass(frozen=True)
class Job:
    id: int
    kind: str
    lane: str
    payload: dict = field(default_factory=dict)
    document_id: int | None = None
    attempts: int = 0
    requested_by: int | None = None


class JobQueue(Protocol):
    """워커가 쓰는 줄. 작업을 넣는 일은 UnitOfWork 의 `uow.jobs.enqueue(...)` 로 한다."""

    def claim_next(self, lane: str) -> Job | None: ...
    def complete(self, job: Job, result: dict | None = None) -> None: ...
    def fail(self, job: Job, error: str) -> None: ...
    def wait(self, job: Job, run_after: datetime, reason: str | None = None) -> None: ...
    def requeue_running(self) -> int: ...
    def release_due_waiting(self) -> int: ...
