"""AI 줄 작업 처리기(analyze, answer, category_review)와 예약 고리 일 (설계 §5.1, §5.3, §6.6).

일의 순서는 조립 상자(container)에서 받는다. 처리 결과가 "미룸"이나 "포기"면 일의 순서가 작업 표를
이미 적었으므로 JobStateRecorded를 올려 줄 처리기가 complete/fail을 부르지 않게 한다.
"""
from app.application.ports.job_control import JobStateRecorded
from app.application.ports.jobs import Job

RECORDED_OUTCOMES = ("deferred", "failed")
HANDLERS = (
    ("analyze", "ai.analyze_document"),
    ("answer", "ai.answer_question"),
    ("category_review", "ai.review_categories"),
)
SCHEDULES = (
    ("ai.report_state", "ai.report_state"),
    ("ai.release_waits", "ai.release_waits"),
    ("ai.category_review_check", "ai.check_category_review"),
)


def _handler(service):
    def handle(job: Job) -> None:
        outcome = service.run(job.id, job.payload)
        if outcome in RECORDED_OUTCOMES:
            raise JobStateRecorded(outcome)

    return handle


def register(registry, container) -> None:
    if container is None:
        return
    for kind, name in HANDLERS:
        registry.handler(kind, "ai", _handler(container.get(name)))
    for task, name in SCHEDULES:
        registry.schedule(task, container.get(name).run)
