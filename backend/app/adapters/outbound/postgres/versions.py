"""버전 읽기 저장소(FR71). 쌓는 일은 PgDocumentVersionRepository.add_snapshot 이 한다."""
from psycopg.rows import dict_row

from app.adapters.outbound.postgres.snapshot_bodies import SnapshotBodies

_SELECT = (
    "SELECT v.version_no, v.snapshot, v.changed_by_kind, v.changed_by, v.change_set_id, v.created_at, "
    "a.login_id AS changed_by_login FROM document_versions v LEFT JOIN accounts a ON a.id = v.changed_by "
    "WHERE v.document_id = %s"
)


class PgVersionReadRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def _q(self, sql: str, params=()):
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(sql, params)
        return cur

    def _hydrated(self, rows: list[dict]) -> list[dict]:
        bodies = SnapshotBodies(self._c)
        for row in rows:
            row["snapshot"] = bodies.hydrate(row["snapshot"])
        return rows

    def list(self, doc_id: int) -> list[dict]:
        return self._hydrated(self._q(_SELECT + " ORDER BY v.version_no DESC", (doc_id,)).fetchall())

    def get(self, doc_id: int, version_no: int) -> dict | None:
        rows = self._hydrated(self._q(_SELECT + " AND v.version_no = %s", (doc_id, version_no)).fetchall())
        return rows[0] if rows else None

    def uncategorized_id(self) -> int | None:
        row = self._q("SELECT id FROM categories WHERE description = 'uncategorized' AND created_by_kind = 'system' "
                      "LIMIT 1").fetchone()
        return row["id"] if row else None

    def category_info(self, category_id: int) -> dict | None:
        """살아 있는 카테고리의 이름과 경로. 지워졌으면 None."""
        rows = self._q(
            "WITH RECURSIVE up AS (SELECT id, parent_id, name, color_index, deleted_at, 0 AS lvl FROM categories "
            "WHERE id = %s UNION ALL SELECT c.id, c.parent_id, c.name, c.color_index, c.deleted_at, up.lvl + 1 "
            "FROM categories c JOIN up ON c.id = up.parent_id) SELECT * FROM up ORDER BY lvl DESC",
            (category_id,)).fetchall()
        if not rows or rows[-1]["deleted_at"] is not None:
            return None
        me = rows[-1]
        return {"id": me["id"], "name": me["name"], "color_index": me["color_index"] or 0,
                "path": [{"id": r["id"], "name": r["name"]} for r in rows]}
