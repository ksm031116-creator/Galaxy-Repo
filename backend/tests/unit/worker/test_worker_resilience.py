"""worker가 데이터베이스 끊김 같은 예외에 죽지 않고, SIGTERM에 지금 작업을 끝낸 뒤 멈추는지 (코드 리뷰)."""
import asyncio

from app.adapters.inbound.worker import main as worker_main
from app.adapters.inbound.worker.registry_core import JobHandlerRegistry
from app.adapters.inbound.worker.runner import LaneRunner
from app.application.ports.jobs import Job


class FlakyQueue:
    """처음 claim_next는 연결 끊김, 그다음 작업 하나, 그 뒤로는 빈 줄. complete도 한 번 실패한다."""

    def __init__(self):
        self.calls = 0
        self.completed = []
        self.failed = []
        self.complete_errors = 1

    def claim_next(self, lane):
        self.calls += 1
        if self.calls == 1:
            raise ConnectionError("server closed the connection unexpectedly")
        if self.calls == 2:
            return Job(1, "x", lane, {})
        return None

    def complete(self, job, result=None):
        if self.complete_errors:
            self.complete_errors -= 1
            raise ConnectionError("lost while completing")
        self.completed.append(job)

    def fail(self, job, error):
        self.failed.append((job, error))


def test_run_once_survives_errors_from_the_queue():
    q = FlakyQueue()
    r = JobHandlerRegistry()
    r.handler("x", "ingest", lambda job: None)
    runner = LaneRunner("ingest", q, r)
    assert runner.run_once() is False  # claim_next 실패: 쉬었다가 다시
    assert runner.run_once() is True  # 작업은 했지만 complete가 실패해도 죽지 않는다
    assert runner.run_once() is False


def test_failed_job_error_keeps_the_exception_type_name():
    class Q(FlakyQueue):
        def claim_next(self, lane):
            self.calls += 1
            return Job(2, "x", lane, {}) if self.calls == 1 else None

    q = Q()
    r = JobHandlerRegistry()

    def boom(job):
        raise KeyError("document_id")

    r.handler("x", "ingest", boom)
    LaneRunner("ingest", q, r).run_once()
    assert q.failed[0][1] == "KeyError: 'document_id'"


def test_lane_loop_keeps_going_after_an_unexpected_error_and_stops_on_request():
    class Runner:
        lane = "ingest"

        def __init__(self):
            self.n = 0

        def run_once(self):
            self.n += 1
            if self.n == 1:
                raise RuntimeError("unexpected")
            if self.n >= 3:
                stop.set()
            return True

    async def scenario():
        global stop
        stop = asyncio.Event()
        runner = Runner()
        await asyncio.wait_for(worker_main._lane_loop(runner, True, stop, idle=0.01, max_backoff=0.02), 5)
        return runner.n

    assert asyncio.run(scenario()) == 3


def test_scheduler_loop_survives_heartbeat_errors(monkeypatch):
    calls = []

    class Sched:
        def run_due(self):
            calls.append(1)
            if len(calls) >= 2:
                stop.set()

    def bad_heartbeat():
        raise OSError("disk full")

    monkeypatch.setattr(worker_main, "touch_heartbeat", bad_heartbeat)

    async def scenario():
        global stop
        stop = asyncio.Event()

        class W:
            scheduler = Sched()

        await asyncio.wait_for(worker_main._scheduler_loop(W(), stop, interval=0.01), 5)

    asyncio.run(scenario())
    assert len(calls) == 2


def test_sigterm_finishes_the_current_job_then_stops():
    order = []

    class Runner:
        lane = "ai"

        def run_once(self):
            order.append("job started")
            stop.set()  # 작업 도중 SIGTERM
            order.append("job finished")
            return True

    async def scenario():
        global stop
        stop = asyncio.Event()
        await asyncio.wait_for(worker_main._lane_loop(Runner(), True, stop, idle=0.01), 5)

    asyncio.run(scenario())
    assert order == ["job started", "job finished"]


def test_install_stop_handlers_sets_the_event_on_sigterm():
    import os
    import signal

    async def scenario():
        stop = asyncio.Event()
        worker_main.install_stop_handlers(asyncio.get_running_loop(), stop)
        os.kill(os.getpid(), signal.SIGTERM)
        await asyncio.wait_for(stop.wait(), 2)
        return stop.is_set()

    assert asyncio.run(scenario()) is True
