"""AiJobStore의 PostgreSQL 구현. jobs 표에 SQL을 바로 쓴다(작업 꺼내기·끝내기는 JobQueue의 일)."""
from collections.abc import Mapping
from datetime import datetime

from psycopg.types.json import Jsonb

from app.application.ports.ai_jobs import JobView

PENDING = ("queued", "running", "waiting_quota")


class PgAiJobStore:
    def __init__(self, conn) -> None:
        self._conn = conn

    def enqueue(self, kind: str, lane: str, payload: Mapping, *, priority: int = 0,
                requested_by: int | None = None, document_id: int | None = None) -> int:
        return self._conn.execute(
            "INSERT INTO jobs (kind, lane, payload, priority, requested_by, document_id)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (kind, lane, Jsonb(dict(payload)), priority, requested_by, document_id),
        ).fetchone()[0]

    def get(self, job_id: int) -> JobView | None:
        row = self._conn.execute(
            "SELECT id, kind, lane, status, attempts, payload, result, last_error, requested_by, document_id"
            " FROM jobs WHERE id = %s",
            (job_id,),
        ).fetchone()
        if row is None:
            return None
        return JobView(row[0], row[1], row[2], row[3], row[4], row[5] or {}, row[6], row[7], row[8], row[9])

    def has_pending(self, kind: str) -> bool:
        return self._conn.execute(
            "SELECT EXISTS (SELECT 1 FROM jobs WHERE kind = %s AND status = ANY(%s))", (kind, list(PENDING))
        ).fetchone()[0]

    def set_result(self, job_id: int, result: Mapping) -> None:
        self._conn.execute("UPDATE jobs SET result = %s WHERE id = %s", (Jsonb(dict(result)), job_id))

    def defer(self, job_id: int, run_after: datetime, *, waiting_quota: bool, uncount_attempt: bool,
              last_error: str | None, payload_patch: Mapping | None = None) -> None:
        self._conn.execute(
            "UPDATE jobs SET status = %s, run_after = %s,"
            " attempts = CASE WHEN %s THEN greatest(attempts - 1, 0) ELSE attempts END,"
            " locked_at = NULL, locked_by = NULL, last_error = %s, payload = payload || %s WHERE id = %s",
            ("waiting_quota" if waiting_quota else "queued", run_after, uncount_attempt, last_error,
             Jsonb(dict(payload_patch or {})), job_id),
        )

    def fail(self, job_id: int, last_error: str) -> None:
        self._conn.execute(
            "UPDATE jobs SET status = 'failed', last_error = %s, locked_at = NULL, locked_by = NULL WHERE id = %s",
            (last_error, job_id),
        )

    def owner_account_id(self) -> int | None:
        row = self._conn.execute("SELECT id FROM accounts WHERE role = 'owner' ORDER BY id LIMIT 1").fetchone()
        return row[0] if row else None

    def release_waiting_due(self, now: datetime) -> int:
        # 시계는 밖에서 받는다. 작업 줄이 바로 꺼낼 수 있게 run_after도 지금(데이터베이스 시각)으로 당긴다.
        return self._conn.execute(
            "UPDATE jobs SET status = 'queued', run_after = least(run_after, now())"
            " WHERE lane = 'ai' AND status = 'waiting_quota' AND run_after <= %s", (now,)).rowcount

    def release_waiting_for(self, reasons: tuple[str, ...]) -> int:
        return self._conn.execute(
            "UPDATE jobs SET status = 'queued', run_after = least(run_after, now())"
            " WHERE lane = 'ai' AND status = 'waiting_quota' AND last_error LIKE ANY(%s)",
            ([r + "%" for r in reasons],)).rowcount
