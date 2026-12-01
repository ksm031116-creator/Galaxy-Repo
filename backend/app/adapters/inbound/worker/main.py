"""worker 진입점. 두 줄(ingest, ai)과 1분 예약 고리를 돌린다(설계 §5.1)."""
import asyncio
import logging
import os
import signal
import time
from dataclasses import dataclass
from pathlib import Path

from app.adapters.inbound.worker.preflight import AiLaneState, ai_lane_state
from app.adapters.inbound.worker.registry import HANDLER_MODULES
from app.adapters.inbound.worker.registry_core import JobHandlerRegistry, load_handlers
from app.adapters.inbound.worker.runner import LaneRunner, Scheduler
from app.application.ports.jobs import Job
from app.bootstrap.container import Container, build_container
from app.bootstrap.settings import Settings, load_settings

log = logging.getLogger("worker")
HEARTBEAT_FILE = Path(os.environ.get("WORKER_HEARTBEAT_FILE", "/tmp/worker-ready"))
LANE_IDLE_SECONDS = 0.5  # 처음에는 2초였다. 자료를 하나씩 이어서 넣을 때(가져오기) 작업마다 최대 2초를 쉬어 느렸다
SCHEDULER_SECONDS = 60.0
MAX_BACKOFF_SECONDS = 30.0


class IdleQueue:
    """작업 표 어댑터가 붙기 전(단계 1 이전)에는 아무 일도 꺼내지 않는다."""

    def claim_next(self, lane: str) -> Job | None:
        return None

    def complete(self, job: Job) -> None: ...

    def fail(self, job: Job, error: str) -> None: ...


@dataclass
class Worker:
    lanes: list[LaneRunner]
    scheduler: Scheduler
    registry: JobHandlerRegistry
    ai_enabled: bool


def build_worker(settings: Settings, container: Container | None) -> Worker:
    state = ai_lane_state(settings)  # API 키가 있으면 여기서 막힌다
    registry = JobHandlerRegistry()
    load_handlers(registry, HANDLER_MODULES, container)
    queue = (container.get_optional("job_queue") if container else None) or IdleQueue()
    scheduler = Scheduler(registry.scheduled, on_error=lambda name, e: log.error("scheduled task %s failed: %s", name, e))
    return Worker(
        lanes=[LaneRunner("ingest", queue, registry), LaneRunner("ai", queue, registry)],
        scheduler=scheduler,
        registry=registry,
        ai_enabled=state is AiLaneState.READY,
    )


def touch_heartbeat() -> None:
    HEARTBEAT_FILE.write_text(str(time.time()))


async def _sleep_or_stop(stop: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(stop.wait(), timeout=seconds)
    except asyncio.TimeoutError:
        pass


async def _lane_loop(runner: LaneRunner, enabled: bool, stop: asyncio.Event, idle: float = LANE_IDLE_SECONDS,
                     max_backoff: float = MAX_BACKOFF_SECONDS) -> None:
    """멈추라는 신호가 올 때까지 돈다. 하던 작업은 끝까지 하고 멈춘다. 예상 못 한 오류는 기록하고 쉬었다 다시."""
    backoff = idle
    while not stop.is_set():
        try:
            worked = await asyncio.to_thread(runner.run_once) if enabled else False
            backoff = idle
        except Exception:
            log.exception("lane %s loop error; retrying in %.1fs", getattr(runner, "lane", "?"), backoff)
            await _sleep_or_stop(stop, backoff)
            backoff = min(backoff * 2, max_backoff)
            continue
        if not worked:
            await _sleep_or_stop(stop, idle)


async def _scheduler_loop(worker: Worker, stop: asyncio.Event, interval: float = SCHEDULER_SECONDS) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(worker.scheduler.run_due)
            touch_heartbeat()
        except Exception:
            log.exception("scheduler loop error")
        await _sleep_or_stop(stop, interval)


def install_stop_handlers(loop: asyncio.AbstractEventLoop, stop: asyncio.Event) -> None:
    """SIGTERM·SIGINT가 오면 새 작업을 꺼내지 않고, 지금 작업을 끝낸 뒤 멈춘다(docker compose stop)."""
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):  # 윈도우 등
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop.set))


def recover_running_jobs(container: Container) -> None:
    """켜질 때, 이 worker 이름으로 running 인 채 남은 작업을 줄에 되돌린다(NFR05, 설계 §5.1)."""
    queue = container.get_optional("job_queue")
    if queue is not None and hasattr(queue, "requeue_running"):
        n = queue.requeue_running()
        if n:
            log.warning("requeued %s jobs left running by the previous worker", n)


def wait_for_database(container: Container, attempts: int = 30, delay: float = 2.0) -> None:
    for _ in range(attempts):
        if container.database_is_up():
            return
        time.sleep(delay)
    raise RuntimeError("database is not reachable")


async def run(worker: Worker, stop: asyncio.Event | None = None) -> None:
    stop = stop or asyncio.Event()
    install_stop_handlers(asyncio.get_running_loop(), stop)
    await asyncio.gather(
        _lane_loop(worker.lanes[0], True, stop),
        _lane_loop(worker.lanes[1], worker.ai_enabled, stop),
        _scheduler_loop(worker, stop),
    )
    log.info("worker stopped")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    settings = load_settings(os.environ)
    container = build_container(settings)
    worker = build_worker(settings, container)
    wait_for_database(container)
    recover_running_jobs(container)
    log.info("worker ready: lanes=ingest,ai handlers=%s", "none" if worker.registry.is_empty() else "registered")
    if not worker.ai_enabled:
        log.warning("AI work is waiting: CLAUDE_CODE_OAUTH_TOKEN is not set (ai lane idle, ingest lane running)")
    touch_heartbeat()
    asyncio.run(run(worker))


if __name__ == "__main__":
    main()
