"""한도로 기다리던 AI 작업을 자정(한국 시간) 뒤에 다시 줄에 세우는 예약 일 (AI05).

시계는 조립 상자의 `clock`(시험에서 바꿀 수 있다)을 쓴다. 기본 구현의 `release_due_waiting`은 데이터베이스 시각을 쓰므로
이 일과 겹쳐도 해롭지 않다(둘 다 이미 지난 것만 푼다).
"""
import logging

log = logging.getLogger("worker")


def register(registry, container) -> None:
    if container is None:
        return
    uow = container.uow
    clock = container.get("clock")

    def release_quota_waiting() -> None:
        with uow() as u:
            n = u.ai_jobs.release_waiting_due(clock())
        if n:
            log.info("released %s quota-waiting AI jobs", n)

    registry.schedule("release_quota_waiting", release_quota_waiting)
