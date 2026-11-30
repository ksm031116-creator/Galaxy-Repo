"""두 줄 처리기, 처리기 등록부, 1분 예약 고리 (설계 §5.1)."""
import pytest

from app.adapters.inbound.worker.registry_core import JobHandlerRegistry, load_handlers
from app.adapters.inbound.worker.runner import LaneRunner, Scheduler
from app.application.ports.jobs import Job


class FakeQueue:
    def __init__(self, jobs):
        self.jobs = list(jobs)
        self.claimed_lanes = []
        self.done = []
        self.failed = []

    def claim_next(self, lane):
        self.claimed_lanes.append(lane)
        for j in self.jobs:
            if j.lane == lane:
                self.jobs.remove(j)
                return j
        return None

    def complete(self, job):
        self.done.append(job)

    def fail(self, job, error):
        self.failed.append((job, error))


def job(kind="convert", lane="ingest", id=1):
    return Job(id=id, kind=kind, lane=lane, payload={})


def test_registry_rejects_duplicate_kind_and_wrong_lane():
    r = JobHandlerRegistry()
    r.handler("convert", "ingest", lambda j: None)
    with pytest.raises(ValueError):
        r.handler("convert", "ingest", lambda j: None)
    with pytest.raises(ValueError):
        r.handler("x", "nope", lambda j: None)


def test_empty_registry_has_no_handlers():
    assert JobHandlerRegistry().handler_for("ingest", "convert") is None


def test_load_handlers_calls_register_of_every_module():
    seen = []

    class Mod:
        @staticmethod
        def register(registry, container):
            seen.append(container)
            registry.handler("a", "ai", lambda j: None)

    r = JobHandlerRegistry()
    load_handlers(r, [Mod], container="C")
    assert seen == ["C"] and r.handler_for("ai", "a") is not None


def test_idle_lane_does_nothing():
    q = FakeQueue([])
    assert LaneRunner("ingest", q, JobHandlerRegistry()).run_once() is False


def test_job_runs_handler_then_completes():
    r = JobHandlerRegistry()
    ran = []
    r.handler("convert", "ingest", ran.append)
    q = FakeQueue([job()])
    assert LaneRunner("ingest", q, r).run_once() is True
    assert ran == [q.done[0]] and not q.failed


def test_handler_error_marks_job_failed_and_lane_survives():
    r = JobHandlerRegistry()

    def boom(j):
        raise RuntimeError("bad")

    r.handler("convert", "ingest", boom)
    q = FakeQueue([job()])
    assert LaneRunner("ingest", q, r).run_once() is True
    assert q.failed[0][1] == "RuntimeError: bad" and not q.done  # 예외 종류 이름도 남긴다


def test_job_without_handler_is_failed_with_clear_error():
    q = FakeQueue([job(kind="mystery")])
    LaneRunner("ingest", q, JobHandlerRegistry()).run_once()
    assert q.failed[0][1] == "job.no_handler:ingest/mystery"


def test_lane_only_claims_its_own_lane():
    q = FakeQueue([job(lane="ai")])
    assert LaneRunner("ingest", q, JobHandlerRegistry()).run_once() is False
    assert q.claimed_lanes == ["ingest"] and len(q.jobs) == 1


def test_scheduler_runs_all_tasks_and_survives_errors():
    ran, errors = [], []

    def bad():
        raise RuntimeError("x")

    s = Scheduler([("bad", bad), ("good", lambda: ran.append(1))], on_error=lambda name, e: errors.append(name))
    s.run_due()
    assert ran == [1] and errors == ["bad"]


def test_scheduler_with_no_tasks_is_fine():
    Scheduler([], on_error=lambda *_: None).run_due()
