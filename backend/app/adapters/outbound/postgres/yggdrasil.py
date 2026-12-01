"""Yggdrasil Diff 읽기 저장소: 지금 있는 자료, 그 자료의 버전들(본문 채움), 관련 변경 로그."""
from psycopg.rows import dict_row

from app.adapters.outbound.postgres.documents import _COLS, PgDocumentRepository
from app.adapters.outbound.postgres.snapshot_bodies import SnapshotBodies

_AUDIT_ACTIONS = ("document.created", "document.updated", "document.analyzed", "document.version_restored",
                  "document.revision_uploaded")


class PgYggdrasilRepository(PgDocumentRepository):
    def live_documents(self, *, document_id: int | None = None, category_ids: list[int] | None = None,
                       limit: int | None = None) -> tuple[list[dict], int]:
        """(최근에 바뀐 순서의 자료들, 조건에 맞는 전체 수). 휴지통의 자료는 없다."""
        where, params = ["deleted_at IS NULL"], []
        if document_id is not None:
            where.append("id = %s")
            params.append(document_id)
        if category_ids is not None:
            where.append("category_id = ANY(%s)")
            params.append(category_ids)
        clause = " AND ".join(where)
        total = self._q(f"SELECT count(*) AS n FROM documents WHERE {clause}", params).fetchone()["n"]
        sql = f"SELECT {_COLS} FROM documents WHERE {clause} ORDER BY updated_at DESC, id DESC"
        if limit is not None:
            sql += " LIMIT %s"
            params = [*params, limit]
        return [self._decorate(r, True) for r in self._q(sql, params).fetchall()], total

    def versions_for(self, doc_ids: list[int]) -> dict[int, list[dict]]:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(
            "SELECT v.document_id, v.version_no, v.snapshot, v.changed_by_kind, v.change_set_id, v.created_at, "
            "a.login_id AS changed_by_login FROM document_versions v LEFT JOIN accounts a ON a.id = v.changed_by "
            "WHERE v.document_id = ANY(%s) ORDER BY v.document_id, v.version_no", (doc_ids,))
        bodies, out = SnapshotBodies(self._c), {i: [] for i in doc_ids}
        for row in cur.fetchall():
            row["snapshot"] = bodies.hydrate(row["snapshot"])
            out[row["document_id"]].append(row)
        return out

    def audit_for(self, doc_ids: list[int]) -> list[dict]:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(
            "SELECT at, action, target_id, actor_kind, actor_login_id, detail FROM audit_log "
            "WHERE (target_type = 'document' AND target_id = ANY(%s) AND action = ANY(%s)) "
            "OR action = 'change_set.reverted' ORDER BY id", (doc_ids, list(_AUDIT_ACTIONS)))
        return cur.fetchall()
