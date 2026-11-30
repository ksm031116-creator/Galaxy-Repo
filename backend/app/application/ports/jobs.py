"""작업 줄 포트. 진짜 구현(작업 표)은 단계 1이 어댑터로 더한다."""
from dataclasses import dataclass, field
from typing import Protocol

LANES = ("ingest", "ai")


@dataclass(frozen=True)
class Job:
    id: int
    kind: str
    lane: str
    payload: dict = field(default_factory=dict)


class JobQueue(Protocol):
    def claim_next(self, lane: str) -> Job | None: ...
    def complete(self, job: Job) -> None: ...
    def fail(self, job: Job, error: str) -> None: ...
