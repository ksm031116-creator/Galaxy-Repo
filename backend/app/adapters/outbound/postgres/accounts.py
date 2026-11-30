"""accounts 와 sessions 저장소 (PostgreSQL). 시각은 부르는 쪽이 넘겨 준다(시계를 바꿔 끼울 수 있게)."""
from psycopg.rows import dict_row

SETUP_HASH_KEY = "auth.setup_code_hash"
_COLS = "id, login_id, role, status, password_hash, failed_logins, locked_until, created_at"


class PgAccountRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def _q(self, sql: str, params=()):
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(sql, params)
        return cur

    def get(self, account_id: int, for_update: bool = False) -> dict | None:
        return self._q(f"SELECT {_COLS} FROM accounts WHERE id = %s" + (" FOR UPDATE" if for_update else ""),
                       (account_id,)).fetchone()

    def find_by_login(self, login_id: str, for_update: bool = False) -> dict | None:
        return self._q(f"SELECT {_COLS} FROM accounts WHERE lower(login_id) = lower(%s)"
                       + (" FOR UPDATE" if for_update else ""), (login_id,)).fetchone()

    def get_owner(self, for_update: bool = False) -> dict | None:
        return self._q(f"SELECT {_COLS} FROM accounts WHERE role = 'owner'" + (" FOR UPDATE" if for_update else "")
                       ).fetchone()

    def count_pending(self) -> int:
        return self._q("SELECT count(*) AS n FROM accounts WHERE status = 'pending'").fetchone()["n"]

    def create_pending(self, login_id: str, password_hash: str, now) -> int | None:
        row = self._q(
            "INSERT INTO accounts (login_id, password_hash, role, status, created_at) "
            "VALUES (%s, %s, 'member', 'pending', %s) ON CONFLICT DO NOTHING RETURNING id",
            (login_id, password_hash, now)).fetchone()
        return row["id"] if row else None

    def reset_to_pending(self, account_id: int, password_hash: str) -> None:
        self._c.execute("UPDATE accounts SET status = 'pending', password_hash = %s, failed_logins = 0, "
                        "locked_until = NULL WHERE id = %s", (password_hash, account_id))

    def set_status(self, account_id: int, status: str) -> None:
        self._c.execute("UPDATE accounts SET status = %s WHERE id = %s", (status, account_id))

    def complete_owner_setup(self, account_id: int, password_hash: str) -> None:
        self._c.execute("UPDATE accounts SET password_hash = %s, status = 'approved', failed_logins = 0, "
                        "locked_until = NULL WHERE id = %s AND role = 'owner'", (password_hash, account_id))

    def record_failure(self, account_id: int, failed_logins: int, locked_until) -> None:
        self._c.execute("UPDATE accounts SET failed_logins = %s, locked_until = %s WHERE id = %s",
                        (failed_logins, locked_until, account_id))

    def reset_failures(self, account_id: int) -> None:
        self._c.execute("UPDATE accounts SET failed_logins = 0, locked_until = NULL WHERE id = %s", (account_id,))

    def list_all(self) -> list[dict]:
        return self._q(f"SELECT {_COLS} FROM accounts WHERE status <> 'deleted' ORDER BY "
                       "(status = 'pending') DESC, id").fetchall()

    # 설정 코드의 지문 (코드 자체는 저장하지 않는다)
    def get_setup_hash(self) -> str | None:
        row = self._c.execute("SELECT value #>> '{}' FROM app_settings WHERE key = %s", (SETUP_HASH_KEY,)).fetchone()
        return row[0] if row else None

    def set_setup_hash(self, code_hash: str) -> None:
        self._c.execute(
            "INSERT INTO app_settings (key, value) VALUES (%s, to_jsonb(%s::text)) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (SETUP_HASH_KEY, code_hash))

    def clear_setup_hash(self) -> None:
        self._c.execute("DELETE FROM app_settings WHERE key = %s", (SETUP_HASH_KEY,))


class PgSessionRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def create(self, token_hash: str, account_id: int, now, expires_at) -> None:
        self._c.execute("INSERT INTO sessions (token_hash, account_id, created_at, last_seen_at, expires_at) "
                        "VALUES (%s, %s, %s, %s, %s)", (token_hash, account_id, now, now, expires_at))

    def get(self, token_hash: str) -> dict | None:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute("SELECT s.token_hash, s.account_id, s.last_seen_at, s.expires_at, a.login_id, a.role, a.status "
                    "FROM sessions s JOIN accounts a ON a.id = s.account_id WHERE s.token_hash = %s", (token_hash,))
        return cur.fetchone()

    def touch(self, token_hash: str, now, expires_at) -> None:
        self._c.execute("UPDATE sessions SET last_seen_at = %s, expires_at = %s WHERE token_hash = %s",
                        (now, expires_at, token_hash))

    def delete(self, token_hash: str) -> None:
        self._c.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))

    def delete_for_account(self, account_id: int) -> None:
        self._c.execute("DELETE FROM sessions WHERE account_id = %s", (account_id,))
