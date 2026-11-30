"""AI 줄 처리기 등록과 "처리기가 작업 상태를 스스로 적음" 신호 (설계 §5.1, §6.4)."""
from app.adapters.inbound.worker import ai_jobs
from app.adapters.inbound.worker.registry_core import JobHandlerRegistry
from app.adapters.inbound.worker.runner import LaneRunner
from app.application.ports.jobs import Job
from app.application.ports.job_control import JobStateRecorded


class FakeQueue:
    def __init__(self, jobs):
        self.jobs = list(jobs)
        self.done, self.failed = [], []

    def claim_next(self, lane):
        return self.jobs.pop(0) if self.jobs else None

    def complete(self, job):
        self.done.append(job)

    def fail(self, job, error):
        self.failed.append((job, error))


class Svc:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def run(self, job_id, payload=None):
        self.calls.append((job_id, payload))
        return self.outcome


class Container:
    def __init__(self, **services):
        self.services = services

    def get(self, name):
        return self.services[name]


def container(analyze="done", answer="done", review="done"):
    return Container(**{
        "ai.analyze_document": Svc(analyze), "ai.answer_question": Svc(answer),
        "ai.review_categories": Svc(review), "ai.report_state": Svc(None),
        "ai.release_waits": Svc(0), "ai.check_category_review": Svc(False),
    })


def test_registers_three_ai_handlers_and_three_schedules():
    r = JobHandlerRegistry()
    ai_jobs.register(r, container())
    for kind in ("analyze", "answer", "category_review"):
        assert r.handler_for("ai", kind) is not None
    assert [name for name, _ in r.scheduled] == ["ai.report_state", "ai.release_waits", "ai.category_review_check"]


def test_without_container_nothing_is_registered():
    r = JobHandlerRegistry()
    ai_jobs.register(r, None)
    assert r.is_empty()


def test_done_outcome_lets_the_runner_complete_the_job():
    r = JobHandlerRegistry()
    c = container()
    ai_jobs.register(r, c)
    q = FakeQueue([Job(1, "analyze", "ai", {"document_id": 10})])
    LaneRunner("ai", q, r).run_once()
    assert q.done and not q.failed
    assert c.services["ai.analyze_document"].calls == [(1, {"document_id": 10})]


def test_deferred_or_failed_outcome_leaves_the_job_row_alone():
    for outcome in ("deferred", "failed"):
        r = JobHandlerRegistry()
        ai_jobs.register(r, container(answer=outcome))
        q = FakeQueue([Job(2, "answer", "ai", {"question": "q"})])
        assert LaneRunner("ai", q, r).run_once() is True
        assert q.done == [] and q.failed == []


def test_runner_ignores_job_state_recorded_from_any_handler():
    r = JobHandlerRegistry()

    def handler(job):
        raise JobStateRecorded("deferred")

    r.handler("x", "ai", handler)
    q = FakeQueue([Job(3, "x", "ai", {})])
    LaneRunner("ai", q, r).run_once()
    assert q.done == [] and q.failed == []
