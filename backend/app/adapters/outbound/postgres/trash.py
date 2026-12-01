"""휴지통 저장소, 카테고리 나무 읽기, 변경 로그 읽기 (PostgreSQL)."""
from psycopg.rows import dict_row

from app.adapters.outbound.postgres.analysis_store import CATEGORY_LOCK_KEY
from app.adapters.outbound.postgres.documents import _COLS, PgDocumentRepository


class PgTrashRepository(PgDocumentRepository):
    """휴지통에 든 자료만 다룬다. 장식(카테고리 경로, 올린 사람)은 자료 저장소의 것을 그대로 쓴다."""

    def list_trashed(self) -> list[dict]:
        rows = self._q(f"SELECT {_COLS} FROM documents WHERE deleted_at IS NOT NULL "
                       "ORDER BY deleted_at DESC, id DESC").fetchall()
        return [self._decorate(r, False) for r in rows]

    def get_trashed(self, doc_id: int, for_update: bool = False) -> dict | None:
        row = self._q(f"SELECT {_COLS} FROM documents WHERE id = %s AND deleted_at IS NOT NULL"
                      + (" FOR UPDATE" if for_update else ""), (doc_id,)).fetchone()
        return self._decorate(row, True) if row else None

    def restore(self, doc_id: int, category_id: int) -> None:
        self._c.execute("UPDATE documents SET deleted_at = NULL, deleted_by = NULL, purge_after = NULL, "
                        "category_id = %s, updated_at = now() WHERE id = %s", (category_id, doc_id))

    def uncategorized_id(self) -> int:
        return self._c.execute("SELECT id FROM categories WHERE description = 'uncategorized' "
                               "AND created_by_kind = 'system' LIMIT 1").fetchone()[0]


class PgCategoryTreeRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def graph(self) -> dict[int, dict]:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute("SELECT id, parent_id, merged_into_id, deleted_at IS NOT NULL AS deleted FROM categories")
        return {r["id"]: {"parent_id": r["parent_id"], "deleted": r["deleted"], "merged_into_id": r["merged_into_id"]}
                for r in cur.fetchall()}

    def descendants(self, category_id: int) -> list[int]:
        rows = self._c.execute(
            "WITH RECURSIVE d AS (SELECT id FROM categories WHERE id = %s UNION "
            "SELECT c.id FROM categories c JOIN d ON c.parent_id = d.id WHERE c.deleted_at IS NULL) "
            "SELECT id FROM d", (category_id,)).fetchall()
        return sorted({r[0] for r in rows} | {category_id})

    def live_info(self, category_id: int) -> dict | None:
        """살아 있는 카테고리의 이름·경로. 지우는 흐름의 첫 읽기라서 카테고리 잠금도 여기서 잡는다
        (AI 정리가 자료를 그 카테고리로 옮기는 중에 지워지지 않게)."""
        self._c.execute("SELECT pg_advisory_xact_lock(%s)", (CATEGORY_LOCK_KEY,))
        row = self._c.execute(
            "SELECT name, (description = 'uncategorized' AND created_by_kind = 'system') FROM categories "
            "WHERE id = %s AND deleted_at IS NULL", (category_id,)).fetchone()
        if row is None:
            return None
        path = self._c.execute(
            "WITH RECURSIVE up AS (SELECT id, parent_id, name, 0 AS lvl FROM categories WHERE id = %s "
            "UNION ALL SELECT c.id, c.parent_id, c.name, up.lvl + 1 FROM categories c JOIN up ON c.id = up.parent_id) "
            "SELECT name FROM up ORDER BY lvl DESC", (category_id,)).fetchall()
        return {"id": category_id, "name": row[0], "is_uncategorized": bool(row[1]), "path": [p[0] for p in path]}

    def live_document_count(self, ids: list[int]) -> int:
        return self._c.execute("SELECT count(*) FROM documents WHERE category_id = ANY(%s) AND deleted_at IS NULL",
                               (ids,)).fetchone()[0]

    def soft_delete(self, ids: list[int]) -> None:
        self._c.execute("UPDATE categories SET deleted_at = now() WHERE id = ANY(%s) AND deleted_at IS NULL", (ids,))


class PgAuditReadRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def list(self, *, actor_kind=None, login_id=None, action=None, document_id=None, before_id=None,
             limit=50) -> list[dict]:
        conds, params = [], []
        if actor_kind:
            conds.append("actor_kind = %s")
            params.append(actor_kind)
        if login_id:
            conds.append("(actor_login_id = %s OR on_behalf_of = %s)")
            params += [login_id, login_id]
        if action:
            conds.append("action = %s")
            params.append(action)
        if document_id is not None:
            conds.append("target_type = 'document' AND target_id = %s")
            params.append(document_id)
        if before_id is not None:
            conds.append("id < %s")
            params.append(before_id)
        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute("SELECT id, at, actor_kind, actor_login_id, on_behalf_of, action, target_type, target_id, "
                    f"target_title, detail FROM audit_log {where} ORDER BY id DESC LIMIT %s", (*params, limit))
        return cur.fetchall()
