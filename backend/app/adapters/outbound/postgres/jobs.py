"""작업 표 저장소와 워커용 줄(JobQueue) (설계 §5.1)."""
import json
from collections.abc import Callable
from datetime import datetime

from psycopg.rows import dict_row

from app.application.ports.jobs import Job
from app.domain.document_status import on_pick, retry_delay_seconds


def _job(row: dict) -> Job:
    return Job(id=row["id"], kind=row["kind"], lane=row["lane"], payload=row["payload"] or {},
               document_id=row["document_id"], attempts=row["attempts"], requested_by=row["requested_by"])


class PgJobRepository:
    """연결 하나 위에서 도는 작업 표 조작. UnitOfWork 에서는 `uow.jobs` 로 쓴다."""

    def __init__(self, conn) -> None:
        self._c = conn

    def _q(self, sql, params=()):
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(sql, params)
        return cur

    def enqueue(self, kind: str, lane: str, payload: dict | None = None, document_id: int | None = None,
                requested_by: int | None = None, priority: int = 0, run_after: datetime | None = None) -> int:
        row = self._c.execute(
            "INSERT INTO jobs (kind, lane, payload, document_id, requested_by, priority, run_after) "
            "VALUES (%s,%s,%s::jsonb,%s,%s,%s,COALESCE(%s, now())) RETURNING id",
            (kind, lane, json.dumps(payload or {}, ensure_ascii=False), document_id, requested_by, priority,
             run_after)).fetchone()
        return row[0]

    def get(self, job_id: int) -> dict | None:
        return self._q("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()

    def claim_next(self, lane: str, worker: str) -> Job | None:
        """꺼내는 순간 횟수를 올린다. 3번을 넘은 작업은 실행하지 않고 failed 로 두고 다음을 본다."""
        while True:
            row = self._q(
                "SELECT * FROM jobs WHERE lane = %s AND status = 'queued' AND run_after <= now() "
                "ORDER BY priority DESC, created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED", (lane,)).fetchone()
            if row is None:
                return None
            pick = on_pick(row["attempts"])
            if not pick.should_run:
                self._c.execute(
                    "UPDATE jobs SET status = 'failed', attempts = %s, last_error = %s, locked_at = NULL, "
                    "locked_by = NULL WHERE id = %s", (pick.attempts, "job.too_many_attempts", row["id"]))
                continue
            self._c.execute(
                "UPDATE jobs SET status = 'running', attempts = %s, locked_at = now(), locked_by = %s WHERE id = %s",
                (pick.attempts, worker, row["id"]))
            row["attempts"] = pick.attempts
            return _job(row)

    def complete(self, job_id: int, result: dict | None) -> None:
        self._c.execute(
            "UPDATE jobs SET status = 'done', result = COALESCE(%s::jsonb, result), locked_at = NULL, locked_by = NULL WHERE id = %s",
            (json.dumps(result) if result is not None else None, job_id))

    def fail(self, job: Job, error: str) -> None:
        delay = retry_delay_seconds(max(job.attempts, 1)) if job.lane == "ingest" else None
        if delay is None:
            self._c.execute(
                "UPDATE jobs SET status = 'failed', last_error = %s, locked_at = NULL, locked_by = NULL WHERE id = %s",
                (error[:2000], job.id))
        else:
            self._c.execute(
                "UPDATE jobs SET status = 'queued', last_error = %s, run_after = now() + make_interval(secs => %s), "
                "locked_at = NULL, locked_by = NULL WHERE id = %s", (error[:2000], delay, job.id))

    def wait(self, job_id: int, run_after: datetime, reason: str | None) -> None:
        """한도 등으로 미룬다. 횟수에 세지 않는다(attempts 를 1 내린다)."""
        self._c.execute(
            "UPDATE jobs SET status = 'waiting_quota', run_after = %s, last_error = %s, attempts = GREATEST(attempts - 1, 0), "
            "locked_at = NULL, locked_by = NULL WHERE id = %s", (run_after, reason, job_id))

    def requeue_running(self, worker: str) -> int:
        return self._c.execute(
            "UPDATE jobs SET status = 'queued', locked_at = NULL, locked_by = NULL WHERE status = 'running' "
            "AND locked_by = %s", (worker,)).rowcount

    def release_due_waiting(self) -> int:
        return self._c.execute(
            "UPDATE jobs SET status = 'queued' WHERE status = 'waiting_quota' AND run_after <= now()").rowcount

    def enqueue_daily(self, kind: str, lane: str) -> bool:
        """하루에 한 번만 넣는다(예약 고리). 넣었으면 True."""
        return self._c.execute(
            "INSERT INTO jobs (kind, lane) SELECT %s, %s WHERE NOT EXISTS ("
            "SELECT 1 FROM jobs WHERE kind = %s AND created_at > now() - interval '1 day')",
            (kind, lane, kind)).rowcount == 1

    def queue_counts(self) -> dict:
        rows = self._q(
            "SELECT lane, count(*) AS n FROM jobs WHERE status IN ('queued','running','waiting_quota') GROUP BY lane"
        ).fetchall()
        out = {"ingest": 0, "ai": 0}
        out.update({r["lane"]: r["n"] for r in rows})
        return out


class PgJobQueue:
    """워커가 쓰는 줄. 호출마다 새 연결로 한 묶음을 끝낸다."""

    def __init__(self, connect: Callable, worker_name: str) -> None:
        self._connect = connect
        self.worker_name = worker_name

    def _do(self, fn):
        conn = self._connect()
        try:
            result = fn(PgJobRepository(conn))
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def claim_next(self, lane: str) -> Job | None:
        return self._do(lambda r: r.claim_next(lane, self.worker_name))

    def complete(self, job: Job, result: dict | None = None) -> None:
        self._do(lambda r: r.complete(job.id, result))

    def fail(self, job: Job, error: str) -> None:
        self._do(lambda r: r.fail(job, error))

    def wait(self, job: Job, run_after: datetime, reason: str | None = None) -> None:
        self._do(lambda r: r.wait(job.id, run_after, reason))

    def requeue_running(self) -> int:
        return self._do(lambda r: r.requeue_running(self.worker_name))

    def release_due_waiting(self) -> int:
        return self._do(lambda r: r.release_due_waiting())

    def enqueue_daily(self, kind: str, lane: str) -> bool:
        return self._do(lambda r: r.enqueue_daily(kind, lane))
