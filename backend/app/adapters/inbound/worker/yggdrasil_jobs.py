"""Yggdrasil 의 worker 일 (FR108).

- 안 쓰는 객체 정리 작업(gc_objects, 변환 줄)과 하루 한 번의 예약.
- 모자란 변경 줄 수 채우기(`fill_diff_stats`): 켜질 때와 그 뒤 1분마다 예약 고리에서, 시간 한도(20초) 안에서만 한다.
  새 버전의 변환·색인, 편집, 되돌리기로 생긴 변경의 줄 수를 화면 요청보다 먼저 세어 둔다. 변환 줄을 막지 않으려고
  작업 줄이 아니라 예약 고리에서 돈다. 실패해도 화면 요청이 직접 세므로 느려질 뿐이다.
"""
import logging

from app.application.ports.objects import KIND_GC_OBJECTS

log = logging.getLogger("worker")
FILL_BUDGET_SECONDS = 20.0


def register(registry, container) -> None:
    if container is None:  # 조립 없이 만든 worker(단위 시험)
        return
    queue = container.get("job_queue")
    registry.handler(KIND_GC_OBJECTS, "ingest", container.get("gc_service").handle)
    filler = container.get("diff_stats_filler")

    def daily_gc() -> None:
        if queue.enqueue_daily(KIND_GC_OBJECTS, "ingest"):
            log.info("queued daily gc_objects")

    def fill_diff_stats() -> None:
        result = filler.run(budget_seconds=FILL_BUDGET_SECONDS)
        if result["computed"]:
            log.info("fill_diff_stats: %s", result)

    registry.schedule("daily_gc_objects", daily_gc)
    registry.schedule("fill_diff_stats", fill_diff_stats)
