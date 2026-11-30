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
        """작업을 하나 처리했으면 True, 할 일이 없으면 False."""
        job = self._queue.claim_next(self.lane)
        if job is None:
            return False
        handler = self._registry.handler_for(self.lane, job.kind)
        if handler is None:
            self._queue.fail(job, f"job.no_handler:{self.lane}/{job.kind}")
            return True
        try:
            handler(job)
        except JobStateRecorded as recorded:  # 처리기가 작업 상태(미룸·포기)를 이미 적었다
            log.info("job %s/%s #%s: %s", self.lane, job.kind, job.id, recorded.outcome)
        except Exception as exc:  # 한 작업이 줄 전체를 멈추지 않게 한다
            log.exception("job failed: %s/%s #%s", self.lane, job.kind, job.id)
            self._queue.fail(job, str(exc))
        else:
            self._queue.complete(job)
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
