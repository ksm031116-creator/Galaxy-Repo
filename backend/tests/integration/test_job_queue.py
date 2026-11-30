"""작업 줄(설계 §5.1): 줄별 꺼내기, 횟수, 재시도, 대기, 껐다 켠 뒤 되살리기, 동시 꺼내기."""
import threading
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from app.adapters.inbound.worker.registry_core import JobHandlerRegistry
from app.adapters.inbound.worker.runner import LaneRunner
from app.adapters.outbound.postgres.jobs import PgJobQueue, PgJobRepository


@pytest.fixture
def connect(migrated_url):
    def make():
        return psycopg.connect(migrated_url)

    with make() as c:
        c.execute("DELETE FROM jobs")
        c.commit()
    return make


@pytest.fixture
def queue(connect):
    return PgJobQueue(connect, "worker-a")


def enqueue(connect, kind="convert", lane="ingest", **kw):
    with connect() as c:
        jid = PgJobRepository(c).enqueue(kind, lane, kw.pop("payload", {}), **kw)
        c.commit()
    return jid


def row(connect, jid):
    with connect() as c:
        return PgJobRepository(c).get(jid)


def test_claim_orders_by_priority_then_age_and_isolates_lanes(connect, queue):
    old = enqueue(connect)
    newer = enqueue(connect)
    urgent = enqueue(connect, priority=5)
    ai = enqueue(connect, "answer", "ai")
    assert [queue.claim_next("ingest").id for _ in range(3)] == [urgent, old, newer]
    assert queue.claim_next("ingest") is None
    assert queue.claim_next("ai").id == ai


def test_claim_increments_attempts_and_locks(connect, queue):
    jid = enqueue(connect, payload={"document_id": 7})
    job = queue.claim_next("ingest")
    assert (job.attempts, job.payload) == (1, {"document_id": 7})
    r = row(connect, jid)
    assert r["status"] == "running" and r["attempts"] == 1 and r["locked_by"] == "worker-a" and r["locked_at"]


def test_future_run_after_is_not_claimed(connect, queue):
    enqueue(connect, run_after=datetime.now(timezone.utc) + timedelta(minutes=5))
    assert queue.claim_next("ingest") is None


def test_job_beyond_three_attempts_fails_without_running(connect, queue):
    jid = enqueue(connect)
    with connect() as c:
        c.execute("UPDATE jobs SET attempts = 3 WHERE id = %s", (jid,))
        c.commit()
    nxt = enqueue(connect)
    assert queue.claim_next("ingest").id == nxt  # 실패 처리하고 다음 것을 꺼낸다
    r = row(connect, jid)
    assert r["status"] == "failed" and r["attempts"] == 4 and r["last_error"] == "job.too_many_attempts"


def test_complete_stores_result(connect, queue):
    jid = enqueue(connect)
    job = queue.claim_next("ingest")
    queue.complete(job, {"ok": True})
    r = row(connect, jid)
    assert r["status"] == "done" and r["result"] == {"ok": True} and r["locked_by"] is None


def test_ingest_retry_schedule_follows_attempts(connect, queue):
    """1번째 실패 30초, 2번째 120초, 3번째는 포기."""
    jid = enqueue(connect)
    delays = []
    for _ in range(3):
        with connect() as c:
            c.execute("UPDATE jobs SET run_after = now(), status = 'queued' WHERE id = %s", (jid,))
            c.commit()
        job = queue.claim_next("ingest")
        queue.fail(job, "boom")
        with connect() as c:
            status, left = c.execute(
                "SELECT status, extract(epoch FROM run_after - now()) FROM jobs WHERE id = %s", (jid,)).fetchone()
        delays.append((status, round(left / 10) * 10 if status == "queued" else None))
    assert delays == [("queued", 30), ("queued", 120), ("failed", None)]
    assert row(connect, jid)["attempts"] == 3


def test_ai_failure_is_not_retried_by_the_queue(connect, queue):
    enqueue(connect, "analyze", "ai")
    job = queue.claim_next("ai")
    queue.fail(job, "bad json")
    assert row(connect, job.id)["status"] == "failed"


def test_wait_does_not_count_the_attempt_and_release_requeues(connect, queue):
    enqueue(connect, "answer", "ai")
    job = queue.claim_next("ai")
    queue.wait(job, datetime.now(timezone.utc) + timedelta(hours=1), "ai.quota")
    r = row(connect, job.id)
    assert r["status"] == "waiting_quota" and r["attempts"] == 0 and r["last_error"] == "ai.quota"
    assert queue.claim_next("ai") is None and queue.release_due_waiting() == 0
    with connect() as c:
        c.execute("UPDATE jobs SET run_after = now() - interval '1 second' WHERE id = %s", (job.id,))
        c.commit()
    assert queue.release_due_waiting() == 1
    assert queue.claim_next("ai").id == job.id


def test_crash_recovery_requeues_only_this_workers_running_jobs(connect):
    mine = enqueue(connect)
    theirs = enqueue(connect)
    a, b = PgJobQueue(connect, "worker-a"), PgJobQueue(connect, "worker-b")
    assert a.claim_next("ingest").id == mine
    assert b.claim_next("ingest").id == theirs
    # worker-a 가 죽었다가 같은 이름으로 다시 켜진다
    restarted = PgJobQueue(connect, "worker-a")
    assert restarted.requeue_running() == 1
    assert row(connect, mine)["status"] == "queued" and row(connect, theirs)["status"] == "running"
    again = restarted.claim_next("ingest")
    assert again.id == mine and again.attempts == 2  # 다시 꺼내면 횟수가 오른다


def test_crash_loop_ends_after_three_attempts(connect):
    jid = enqueue(connect)
    for _ in range(3):
        q = PgJobQueue(connect, "worker-a")
        q.requeue_running()
        assert q.claim_next("ingest").id == jid
    q = PgJobQueue(connect, "worker-a")
    q.requeue_running()
    assert q.claim_next("ingest") is None  # 네 번째는 실행하지 않는다
    assert row(connect, jid)["status"] == "failed"


def test_two_workers_never_claim_the_same_job(connect):
    ids = {enqueue(connect) for _ in range(30)}
    got: list[int] = []
    lock = threading.Lock()

    def work(name):
        q = PgJobQueue(connect, name)
        while (job := q.claim_next("ingest")) is not None:
            with lock:
                got.append(job.id)

    threads = [threading.Thread(target=work, args=(f"w{i}",)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(got) == sorted(ids)


def test_runner_uses_the_queue_end_to_end(connect, queue):
    ok, bad = enqueue(connect), enqueue(connect)
    registry = JobHandlerRegistry()

    def handler(job):
        if job.id == bad:
            raise RuntimeError("nope")

    registry.handler("convert", "ingest", handler)
    runner = LaneRunner("ingest", queue, registry)
    assert runner.run_once() and runner.run_once() and not runner.run_once()
    assert row(connect, ok)["status"] == "done"
    r = row(connect, bad)
    assert r["status"] == "queued" and r["last_error"] == "RuntimeError: nope"  # 재시도 대기(예외 종류 이름도 남긴다)


def test_daily_job_is_enqueued_once_per_day(connect, queue):
    assert queue.enqueue_daily("purge", "ingest") is True
    assert queue.enqueue_daily("purge", "ingest") is False


def test_queue_counts(connect, queue):
    enqueue(connect)
    enqueue(connect, "answer", "ai")
    enqueue(connect, "analyze", "ai")
    with connect() as c:
        assert PgJobRepository(c).queue_counts() == {"ingest": 1, "ai": 2}
