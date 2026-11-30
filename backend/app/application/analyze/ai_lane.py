"""AI 줄 작업이 함께 쓰는 규칙: 작업 정보 읽기, AI 멈춤 확인, 사용량 기록, §6.4 실패 처리.

결정 사항:
- 연결·과부하: 1분, 5분, 15분 뒤, 그 뒤로는 15분 간격. 횟수에 세지 않는다(payload의 `_transient_retries`로 센다).
- 한도·로그인 실패·토큰 없음: 작업은 waiting_quota, `ai_paused_until`과 `ai_paused_reason`을 적어 AI 줄 전체를 쉰다.
  한도에서 풀리는 시각을 못 뽑았거나 로그인 문제면 15분 뒤. 횟수에 세지 않는다.
- 시간 초과·틀 검사 실패: 첫 번째면 30초 뒤 한 번 더(센다), 두 번째면 포기.
"""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application.ports.ai_runner import AiCallError, AiTransientError, AiUsage

TRANSIENT_DELAYS_SECONDS = (60, 300, 900)
PAUSE_DEFAULT = timedelta(minutes=15)
COUNTED_RETRY_DELAY = timedelta(seconds=30)
MAX_COUNTED_RUNS = 2
PAUSE_KEY = "ai_paused_until"
PAUSE_REASON_KEY = "ai_paused_reason"
LANGUAGE_KEY = "ai.output_language"

DONE, DEFERRED, FAILED, SKIPPED = "done", "deferred", "failed", "skipped"


@dataclass(frozen=True)
class JobContext:
    job_id: int
    attempts: int
    payload: Mapping
    requested_by: int | None
    document_id: int | None


def load_context(uow, job_id: int, payload: Mapping) -> JobContext:
    view = uow.ai_jobs.get(job_id)
    merged = {**(view.payload if view else {}), **dict(payload or {})}
    document_id = merged.get("document_id") or (view.document_id if view else None)
    requested_by = (view.requested_by if view else None) or merged.get("requested_by")
    if requested_by is None:
        requested_by = uow.ai_jobs.owner_account_id()
    return JobContext(job_id, max(1, view.attempts if view else 1), merged, requested_by, document_id)


def parse_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def active_pause(store, now: datetime) -> tuple[datetime, str] | None:
    until = parse_time(store.get_setting(PAUSE_KEY))
    if until is None or until <= now:
        return None
    reason = store.get_setting(PAUSE_REASON_KEY) or "ai.quota"
    return until, str(reason)


def record_usage(uow_factory, ctx: JobContext, purpose: str, usage: AiUsage | None, model: str | None,
                 duration_ms: int = 0, at: datetime | None = None) -> None:
    """요청한 사람(ctx.requested_by)의 사용량으로 적는다. 센 토큰은 보낸 글 + 받은 글이다(AI03). at: 시계에서 온 시각."""
    if usage is None:
        return
    with uow_factory() as uow:
        uow.analysis_store.record_usage(ctx.job_id, ctx.requested_by, purpose, model, usage.input_tokens,
                                        usage.output_tokens, duration_ms, usage.estimated, at)


def defer_for_pause(uow, ctx: JobContext, until: datetime, reason: str, message: str) -> None:
    uow.ai_jobs.defer(ctx.job_id, until, waiting_quota=True, uncount_attempt=True, last_error=message)


def handle_failure(
    uow_factory,
    clock: Callable[[], datetime],
    ctx: JobContext,
    error: AiCallError,
    on_waiting: Callable[[object, str], None] | None = None,
    on_give_up: Callable[[object, str], None] | None = None,
) -> str:
    now = clock()
    message = str(error)
    with uow_factory() as uow:
        store, jobs = uow.analysis_store, uow.ai_jobs
        if isinstance(error, AiTransientError):
            n = int(ctx.payload.get("_transient_retries", 0) or 0)
            delay = TRANSIENT_DELAYS_SECONDS[min(n, len(TRANSIENT_DELAYS_SECONDS) - 1)]
            jobs.defer(ctx.job_id, now + timedelta(seconds=delay), waiting_quota=False, uncount_attempt=True,
                       last_error=message, payload_patch={"_transient_retries": n + 1})
            return DEFERRED
        if not error.counts_as_attempt:
            until = getattr(error, "retry_at", None) or now + PAUSE_DEFAULT
            store.set_setting(PAUSE_KEY, until.isoformat())
            store.set_setting(PAUSE_REASON_KEY, error.code)
            defer_for_pause(uow, ctx, until, error.code, message)
            if on_waiting:
                on_waiting(store, error.code)
            return DEFERRED
        if ctx.attempts < MAX_COUNTED_RUNS:
            jobs.defer(ctx.job_id, now + COUNTED_RETRY_DELAY, waiting_quota=False, uncount_attempt=False,
                       last_error=message)
            return DEFERRED
        jobs.fail(ctx.job_id, message)
        if on_give_up:
            on_give_up(store, error.code)
        return FAILED
