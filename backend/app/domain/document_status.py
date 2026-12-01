"""자료 상태 여덟 가지와 작업 시도 규칙 (설계서 §4.1, §5.1).

결정 사항:
- 변환에 실패해도 상태는 indexing -> analyzing을 거친다(메타 조각 색인과 파일 이름만으로 한 AI 정리).
  마지막에만 `final_status(convert_failed=True, ...)`로 convert_failed가 된다.
- 변환 줄이 끝내 포기한 경우를 위해 converting/indexing -> convert_failed도 허용한다.
- 재시도와 재시작 복구(§5.1): 변환 줄 작업이 실패해 30초·2분 뒤 다시 돌 때 문서는 converting에 머문다
  (converting -> converting). 워커가 시작되며 running 작업을 queued로 되돌릴 때 문서가 converting/indexing에
  있으면 queued로 돌아가거나(-> queued) 다시 변환을 시작한다(indexing -> converting).
  실행 한 번 없이 포기한 작업은 queued -> convert_failed.
- **convert_failed는 파일 이름으로 검색되는 상태이므로, 처리기는 convert_failed로 바꾸기 전에 메타 조각(ord 0)을
  먼저 만들어 두어야 한다.**
- 가져온 이력(FR114)의 `analyze=false` 는 AI 정리를 건너뛰므로 indexing -> done 을 허용한다(변환 실패면 convert_failed).
- 다시 정리(-> analyzing)와 다시 변환(-> queued)은 done/ai_failed/convert_failed에서 허용한다.
- 검색 가능 상태: analyzing, waiting_ai, done, convert_failed, ai_failed (색인이 끝난 뒤).
- 시도 횟수: 꺼내는 순간 +1. +1한 값이 3을 넘으면 실행하지 않고 failed (그래서 최대 3번 실행).
- 변환 줄 재시도 간격: 1번째 실패 뒤 30초, 2번째 실패 뒤 120초, 3번째 실패는 포기.
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

MAX_ATTEMPTS = 3
INGEST_RETRY_DELAYS_SECONDS: tuple[int, ...] = (30, 120)


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    CONVERTING = "converting"
    INDEXING = "indexing"
    ANALYZING = "analyzing"
    WAITING_AI = "waiting_ai"
    DONE = "done"
    CONVERT_FAILED = "convert_failed"
    AI_FAILED = "ai_failed"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    WAITING_QUOTA = "waiting_quota"


class InvalidTransition(ValueError):
    pass


S = DocumentStatus
_RERUN = frozenset({S.QUEUED, S.ANALYZING})
_DOC_TRANSITIONS: dict[S, frozenset[S]] = {
    S.QUEUED: frozenset({S.CONVERTING, S.CONVERT_FAILED}),
    S.CONVERTING: frozenset({S.CONVERTING, S.INDEXING, S.QUEUED, S.CONVERT_FAILED}),
    S.INDEXING: frozenset({S.CONVERTING, S.QUEUED, S.ANALYZING, S.WAITING_AI, S.DONE, S.CONVERT_FAILED}),
    S.ANALYZING: frozenset({S.WAITING_AI, S.DONE, S.AI_FAILED, S.CONVERT_FAILED}),
    S.WAITING_AI: frozenset({S.ANALYZING, S.AI_FAILED, S.DONE, S.CONVERT_FAILED}),
    S.DONE: _RERUN,
    S.AI_FAILED: _RERUN,
    S.CONVERT_FAILED: _RERUN,
}
_SEARCHABLE = frozenset({S.ANALYZING, S.WAITING_AI, S.DONE, S.CONVERT_FAILED, S.AI_FAILED})

J = JobStatus
_JOB_TRANSITIONS: dict[J, frozenset[J]] = {
    J.QUEUED: frozenset({J.RUNNING, J.FAILED}),
    J.RUNNING: frozenset({J.DONE, J.FAILED, J.QUEUED, J.WAITING_QUOTA}),
    J.DONE: frozenset(),
    J.FAILED: frozenset({J.QUEUED}),
    J.WAITING_QUOTA: frozenset({J.QUEUED}),
}


def allowed_next(status: DocumentStatus) -> frozenset[DocumentStatus]:
    return _DOC_TRANSITIONS[status]


def can_transition(current: DocumentStatus, new: DocumentStatus) -> bool:
    return new in _DOC_TRANSITIONS[current]


def assert_transition(current: DocumentStatus, new: DocumentStatus) -> None:
    if not can_transition(current, new):
        raise InvalidTransition(f"{current.value} -> {new.value}")


def is_searchable(status: DocumentStatus) -> bool:
    return status in _SEARCHABLE


def final_status(convert_failed: bool, ai_failed: bool) -> DocumentStatus:
    """AI 정리가 끝난 뒤의 마지막 상태. 변환 실패가 AI 실패보다 앞선다."""
    if convert_failed:
        return S.CONVERT_FAILED
    return S.AI_FAILED if ai_failed else S.DONE


def can_transition_job(current: JobStatus, new: JobStatus) -> bool:
    return new in _JOB_TRANSITIONS[current]


@dataclass(frozen=True)
class PickResult:
    attempts: int
    should_run: bool
    status: JobStatus  # 꺼낸 뒤 작업 상태: running 또는 failed


def on_pick(stored_attempts: int) -> PickResult:
    """작업을 꺼내는 순간의 규칙. 횟수를 올리고, 3을 넘으면 실행하지 않고 failed."""
    if stored_attempts < 0:
        raise ValueError("attempts must be >= 0")
    attempts = stored_attempts + 1
    if attempts > MAX_ATTEMPTS:
        return PickResult(attempts, False, JobStatus.FAILED)
    return PickResult(attempts, True, JobStatus.RUNNING)


def retry_delay_seconds(attempts: int) -> int | None:
    """변환 줄 작업이 attempts번째로 실패했을 때 다시 하기까지의 초. None이면 포기."""
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    if attempts > len(INGEST_RETRY_DELAYS_SECONDS):
        return None
    return INGEST_RETRY_DELAYS_SECONDS[attempts - 1]
