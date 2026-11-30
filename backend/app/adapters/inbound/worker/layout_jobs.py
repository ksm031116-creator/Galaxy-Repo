"""변환 줄의 `relayout` 처리기(다시 배치, 설계 §9.1-9). 끝나면 줄 처리기가 done으로 적는다."""
from app.application.ports.jobs import Job


def register(registry, container) -> None:
    if container is None:
        return
    service = container.get("galaxy.relayout")

    def handle(job: Job) -> None:
        service.run(job.id, job.payload)

    registry.handler("relayout", "ingest", handle)
