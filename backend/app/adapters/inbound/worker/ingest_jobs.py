"""변환 줄 처리기(convert, fetch, reindex, purge)와 예약 일(설계 §5.1)."""
import logging

log = logging.getLogger("worker")


def register(registry, container) -> None:
    if container is None:  # 조립 없이 만든 worker(단위 시험)
        return
    pipeline = container.get("ingest_pipeline")
    purge = container.get("purge_service")
    queue = container.get("job_queue")
    uow = container.uow
    token_present = container.settings.claude_token_present

    registry.handler("convert", "ingest", pipeline.handle_convert)
    registry.handler("fetch", "ingest", pipeline.handle_fetch)
    registry.handler("reindex", "ingest", pipeline.handle_reindex)
    registry.handler("purge", "ingest", lambda job: purge.purge_due())

    def release_waiting() -> None:
        """한도로 기다리던 작업 중 시각이 지난 것을 다시 줄에 세우고, 지난 AI 멈춤 표시를 지운다."""
        released = queue.release_due_waiting()
        if released:
            log.info("released %s waiting jobs", released)
        with uow() as u:
            u.settings_read.clear_if_past("ai_paused_until")

    def daily_purge() -> None:
        if queue.enqueue_daily("purge", "ingest"):
            log.info("queued daily purge")

    def publish_ai_state() -> None:
        """api 는 토큰을 모르므로 worker 가 있는지 없는지를 설정 표에 적어 둔다(GET /api/status 가 읽는다)."""
        with uow() as u:
            u.settings_read.set("ai.token_present", token_present)

    registry.schedule("release_waiting_jobs", release_waiting)
    registry.schedule("daily_purge", daily_purge)
    registry.schedule("publish_ai_state", publish_ai_state)
