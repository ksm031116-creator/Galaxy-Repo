"""UsageStore의 PostgreSQL 구현: ai_usage 표를 읽어 사용량을 더한다(AI03)."""
from datetime import datetime

from app.application.ports.usage import AccountUsage


class PgUsageStore:
    def __init__(self, conn) -> None:
        self._conn = conn

    def account_role(self, account_id: int | None) -> str | None:
        if account_id is None:
            return None
        row = self._conn.execute("SELECT role FROM accounts WHERE id = %s", (account_id,)).fetchone()
        return row[0] if row else None

    def used_by_account(self, account_id: int, start: datetime, end: datetime) -> int:
        return int(self._conn.execute(
            "SELECT coalesce(sum(counted_tokens), 0) FROM ai_usage WHERE account_id = %s AND at >= %s AND at < %s",
            (account_id, start, end)).fetchone()[0])

    def used_by_members(self, start: datetime, end: datetime) -> int:
        return int(self._conn.execute(
            "SELECT coalesce(sum(u.counted_tokens), 0) FROM ai_usage u JOIN accounts a ON a.id = u.account_id"
            " WHERE a.role = 'member' AND u.at >= %s AND u.at < %s", (start, end)).fetchone()[0])

    def by_account(self, day_start: datetime, week_start: datetime, end: datetime) -> list[AccountUsage]:
        rows = self._conn.execute(
            "SELECT a.id, a.login_id, a.role,"
            " coalesce(sum(u.counted_tokens) FILTER (WHERE u.at >= %s), 0),"
            " coalesce(sum(u.counted_tokens), 0)"
            " FROM accounts a LEFT JOIN ai_usage u ON u.account_id = a.id AND u.at >= %s AND u.at < %s"
            " WHERE a.role = 'owner' OR a.status IN ('approved', 'suspended') OR u.id IS NOT NULL"
            " GROUP BY a.id, a.login_id, a.role ORDER BY (a.role = 'owner') DESC, a.id",
            (day_start, week_start, end)).fetchall()
        return [AccountUsage(r[0], r[1], r[2], int(r[3]), int(r[4])) for r in rows]
