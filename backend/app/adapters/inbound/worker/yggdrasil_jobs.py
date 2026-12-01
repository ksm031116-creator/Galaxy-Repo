"""안 쓰는 객체 정리 작업(gc_objects, 변환 줄)과 하루 한 번의 예약 (FR108)."""
import logging

from app.application.ports.objects import KIND_GC_OBJECTS

log = logging.getLogger("worker")


def register(registry, container) -> None:
    if container is None:  # 조립 없이 만든 worker(단위 시험)
        return
    queue = container.get("job_queue")
    registry.handler(KIND_GC_OBJECTS, "ingest", container.get("gc_service").handle)

    def daily_gc() -> None:
        if queue.enqueue_daily(KIND_GC_OBJECTS, "ingest"):
            log.info("queued daily gc_objects")

    registry.schedule("daily_gc_objects", daily_gc)
