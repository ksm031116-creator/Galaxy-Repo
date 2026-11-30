"""한 줄 처리기와 1분 예약 고리. 시간·대기는 밖에서 받는다(테스트하기 쉽게)."""
import logging
from collections.abc import Callable

from app.adapters.inbound.worker.registry_core import JobHandlerRegistry
from app.application.ports.job_control import JobStateRecorded
from app.application.ports.jobs import JobQueue

log = logging.getLogger("worker")


class LaneRunner:
    def __init__(self, lane: str, queue: JobQueue, registry: JobHandlerRegistry) -> None:
        self.lane = lane
        self._queue = queue
        self._registry = registry

    def run_once(self) -> bool:
        """작업을 하나 처리했으면 True, 할 일이 없거나 줄을 읽지 못했으면 False.

        데이터베이스 연결이 끊겨 claim_next·complete·fail이 실패해도 줄 전체가 멈추지 않는다.
        (완료를 적지 못한 작업은 running으로 남고, worker가 다시 켜질 때 되돌려진다.)
        """
        try:
            job = self._queue.claim_next(self.lane)
        except Exception:
            log.exception("lane %s: could not claim a job", self.lane)
            return False
        if job is None:
            return False
        handler = self._registry.handler_for(self.lane, job.kind)
        try:
            if handler is None:
                self._queue.fail(job, f"job.no_handler:{self.lane}/{job.kind}")
                return True
            try:
                handler(job)
            except JobStateRecorded as recorded:  # 처리기가 작업 상태(미룸·포기)를 이미 적었다
                log.info("job %s/%s #%s: %s", self.lane, job.kind, job.id, recorded.outcome)
            except Exception as exc:  # 한 작업이 줄 전체를 멈추지 않게 한다
                log.exception("job failed: %s/%s #%s", self.lane, job.kind, job.id)
                self._queue.fail(job, f"{type(exc).__name__}: {exc}")
            else:
                self._queue.complete(job)
        except Exception:
            log.exception("lane %s: could not record the outcome of job #%s", self.lane, job.id)
        return True


class Scheduler:
    def __init__(self, tasks: list[tuple[str, Callable[[], None]]], on_error: Callable[[str, Exception], None]) -> None:
        self._tasks = tasks
        self._on_error = on_error

    def run_due(self) -> None:
        for name, fn in self._tasks:
            try:
                fn()
            except Exception as exc:
                self._on_error(name, exc)
