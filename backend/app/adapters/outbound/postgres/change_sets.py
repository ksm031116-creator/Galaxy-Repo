"""AI 작업 묶음 읽기·되돌리기 저장소 (FR72). 묶음을 쌓는 일은 analysis_store 가 한다."""
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


class PgChangeSetRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def _q(self, sql: str, params=()):
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(sql, params)
        return cur

    def list_ai(self, limit: int, before_id: int | None) -> list[dict]:
        return self._q(
            "SELECT cs.id, cs.kind, cs.actor_kind, cs.created_at, cs.summary, cs.reverted_at, a.login_id, "
            "(SELECT count(*) FROM change_items i WHERE i.change_set_id = cs.id) AS item_count "
            "FROM change_sets cs LEFT JOIN accounts a ON a.id = cs.requested_by "
            "WHERE cs.actor_kind = 'ai' AND (%s::bigint IS NULL OR cs.id < %s) ORDER BY cs.id DESC LIMIT %s",
            (before_id, before_id, limit)).fetchall()

    def get(self, set_id: int, for_update: bool = False) -> dict | None:
        return self._q("SELECT id, kind, actor_kind, requested_by, reverted_at FROM change_sets WHERE id = %s"
                       + (" FOR UPDATE" if for_update else ""), (set_id,)).fetchone()

    def items(self, set_id: int) -> list[dict]:
        return self._q("SELECT target_type, target_id, field, before, after FROM change_items "
                       "WHERE change_set_id = %s ORDER BY id", (set_id,)).fetchall()

    def categories(self, ids: list[int]) -> dict[int, dict]:
        rows = self._q("SELECT id, name, merged_into_id FROM categories WHERE id = ANY(%s) AND deleted_at IS NULL",
                       (ids,)).fetchall()
        return {r["id"]: r for r in rows}

    def rename_category(self, category_id: int, name: str) -> None:
        self._c.execute("UPDATE categories SET name = %s WHERE id = %s", (name, category_id))

    def unmerge_category(self, category_id: int) -> None:
        self._c.execute("UPDATE categories SET merged_into_id = NULL WHERE id = %s", (category_id,))

    def mark_reverted(self, set_id: int) -> None:
        self._c.execute("UPDATE change_sets SET reverted_at = now() WHERE id = %s", (set_id,))

    def create_revert_set(self, actor_kind: str, requested_by: int | None, summary: str) -> int:
        return self._c.execute(
            "INSERT INTO change_sets (kind, actor_kind, requested_by, summary) VALUES ('revert', %s, %s, %s) "
            "RETURNING id", (actor_kind, requested_by, summary)).fetchone()[0]

    def add_item(self, set_id: int, target_type: str, target_id: int, field: str, before, after) -> None:
        self._c.execute(
            "INSERT INTO change_items (change_set_id, target_type, target_id, field, before, after) "
            "VALUES (%s,%s,%s,%s,%s,%s)", (set_id, target_type, target_id, field, Jsonb(before), Jsonb(after)))
