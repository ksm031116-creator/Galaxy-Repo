"""Yggdrasil worker 일: 하루 한 번 정리, 1분마다 모자란 줄 수 채우기."""
from app.adapters.inbound.worker import yggdrasil_jobs
from app.adapters.inbound.worker.registry_core import JobHandlerRegistry


class Filler:
    def __init__(self):
        self.calls = []

    def run(self, budget_seconds):
        self.calls.append(budget_seconds)
        return {"computed": 0, "missing": 0}


class Queue:
    def enqueue_daily(self, kind, lane):
        return False


class Container:
    def __init__(self, filler):
        self.things = {"job_queue": Queue(), "gc_service": type("G", (), {"handle": lambda self, job: None})(),
                       "diff_stats_filler": filler}

    def get(self, name):
        return self.things[name]


def test_fill_diff_stats_runs_on_the_schedule_with_a_time_budget():
    filler, r = Filler(), JobHandlerRegistry()
    yggdrasil_jobs.register(r, Container(filler))
    assert [n for n, _ in r.scheduled] == ["daily_gc_objects", "fill_diff_stats"]
    dict(r.scheduled)["fill_diff_stats"]()
    assert filler.calls == [yggdrasil_jobs.FILL_BUDGET_SECONDS] and filler.calls[0] <= 30


def test_nothing_is_registered_without_a_container():
    r = JobHandlerRegistry()
    yggdrasil_jobs.register(r, None)
    assert r.is_empty()
