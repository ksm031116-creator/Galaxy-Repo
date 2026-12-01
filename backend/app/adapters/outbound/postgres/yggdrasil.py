"""Yggdrasil Diff 읽기 저장소: 지금 있는 자료, 그 자료의 버전들, 관련 변경 로그, 본문 글 꺼내기.

목록·나무를 위해 **본문 글 없이** 읽는다: 자료는 지금 본문의 지문(`document_texts.body_hash`)만, 버전은 저장된
스냅샷(본문 대신 `body_hash`) 그대로. 본문 글은 `texts_for` 로 필요한 지문만 꺼낸다.
"""
from psycopg.rows import dict_row

from app.adapters.outbound.postgres.objects import PgObjectRepository
from app.application.objects.store import ObjectStoreService

_AUDIT_ACTIONS = ("document.created", "document.updated", "document.analyzed", "document.version_restored",
                  "document.revision_uploaded")
_ORDERS = {
    "recent": "d.updated_at DESC, d.id DESC",
    # 나무(FR106): 변경이 많은 자료부터, 같으면 최근에 바뀐 것부터
    "commits": "(SELECT count(*) FROM document_versions v WHERE v.document_id = d.id) DESC, d.updated_at DESC, d.id DESC",
}
_SQL_HASH = "encode(sha256(convert_to({}, 'UTF8')), 'hex')"


class PgYggdrasilRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def _q(self, sql: str, params=()):
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(sql, params)
        return cur

    def _categories(self) -> dict[int, dict]:
        rows = {r["id"]: r for r in self._q("SELECT id, parent_id, name, color_index FROM categories").fetchall()}
        out: dict[int, dict] = {}
        for cid, row in rows.items():
            path, cursor, seen = [], row, set()
            while cursor is not None and cursor["id"] not in seen:
                seen.add(cursor["id"])
                path.insert(0, {"id": cursor["id"], "name": cursor["name"]})
                cursor = rows.get(cursor["parent_id"])
            out[cid] = {"id": cid, "name": row["name"], "color_index": row["color_index"] or 0, "path": path}
        return out

    def live_categories(self) -> list[dict]:
        """지워지지 않은 카테고리(id 순): id, parent_id, name, color_index."""
        return self._q("SELECT id, parent_id, name, COALESCE(color_index, 0) AS color_index FROM categories "
                       "WHERE deleted_at IS NULL ORDER BY id").fetchall()

    def live_counts_by_category(self) -> list[dict]:
        """휴지통에 없는 자료를 바로 든 카테고리별로: category_id, documents(자료 수), versions(그 자료들의 버전 수 합)."""
        return self._q(
            "SELECT d.category_id, count(*) AS documents, COALESCE(sum(v.n), 0)::int AS versions FROM documents d "
            "LEFT JOIN (SELECT document_id, count(*) AS n FROM document_versions GROUP BY document_id) v "
            "ON v.document_id = d.id WHERE d.deleted_at IS NULL GROUP BY d.category_id").fetchall()

    def live_documents(self, *, document_id: int | None = None, category_ids: list[int] | None = None,
                       limit: int | None = None, order: str = "recent") -> tuple[list[dict], int]:
        """(고른 자료들, 조건에 맞는 전체 수). 휴지통의 자료는 없다. 본문 글 대신 `body_hash` 를 담는다.

        order: `recent`(최근에 바뀐 순) 또는 `commits`(변경이 많은 순, 같으면 최근 순).
        """
        where, params = ["d.deleted_at IS NULL"], []
        if document_id is not None:
            where.append("d.id = %s")
            params.append(document_id)
        if category_ids is not None:
            where.append("d.category_id = ANY(%s)")
            params.append(category_ids)
        clause = " AND ".join(where)
        total = self._q(f"SELECT count(*) AS n FROM documents d WHERE {clause}", params).fetchone()["n"]
        sql = ("SELECT d.id, d.kind, d.original_name, d.content_hash, d.mime, d.size_bytes, d.title, d.summary, "
               "d.keywords, d.category_id, d.uploaded_by, d.created_at, d.updated_at, a.login_id AS uploader_login, "
               "t.body_hash FROM documents d LEFT JOIN accounts a ON a.id = d.uploaded_by "
               f"LEFT JOIN document_texts t ON t.document_id = d.id WHERE {clause} ORDER BY {_ORDERS[order]}")
        if limit is not None:
            sql += " LIMIT %s"
            params = [*params, limit]
        return self._finish(self._q(sql, params).fetchall()), total

    def live_documents_direct(self, category_ids: list[int], per_category: int) -> tuple[list[dict], int]:
        """(고른 자료들, 그 카테고리들에 바로 든 전체 수). 휴지통의 자료와 지운 카테고리는 없다.

        카테고리마다 따로 변경이 많은 순(같으면 최근 순)으로 per_category 개까지, 쿼리 한 번(창 함수)으로 고른다.
        """
        rows = self._q(
            "SELECT d.id, d.kind, d.original_name, d.content_hash, d.mime, d.size_bytes, d.title, d.summary, "
            "d.keywords, d.category_id, d.uploaded_by, d.created_at, d.updated_at, a.login_id AS uploader_login, "
            "t.body_hash, d.total FROM ("
            "  SELECT d.*, count(*) OVER () AS total, row_number() OVER ("
            "    PARTITION BY d.category_id ORDER BY coalesce(v.n, 0) DESC, d.updated_at DESC, d.id DESC) AS rn"
            "  FROM documents d JOIN categories c ON c.id = d.category_id AND c.deleted_at IS NULL"
            "  LEFT JOIN (SELECT document_id, count(*) AS n FROM document_versions GROUP BY document_id) v"
            "    ON v.document_id = d.id"
            "  WHERE d.deleted_at IS NULL AND d.category_id = ANY(%s)) d "
            "LEFT JOIN accounts a ON a.id = d.uploaded_by LEFT JOIN document_texts t ON t.document_id = d.id "
            "WHERE d.rn <= %s ORDER BY d.category_id, d.rn", (list(category_ids), per_category)).fetchall()
        total = rows[0]["total"] if rows else 0  # 자료가 있는 카테고리는 rn=1 이 늘 남는다
        for r in rows:
            del r["total"]
        return self._finish(rows), total

    def _finish(self, rows: list[dict]) -> list[dict]:
        cats = self._categories() if rows else {}
        for r in rows:
            r["category"] = cats.get(r["category_id"]) if r["category_id"] is not None else None
            login = r.pop("uploader_login")
            r["uploader"] = {"id": r["uploaded_by"], "login_id": login} if r["uploaded_by"] is not None else None
        return rows

    def versions_for(self, doc_ids: list[int]) -> dict[int, list[dict]]:
        """버전 스냅샷을 저장된 모양 그대로(본문 대신 `body_hash`). 본문을 객체 저장소에서 풀지 않는다."""
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(
            "SELECT v.document_id, v.version_no, v.snapshot, v.changed_by_kind, v.change_set_id, v.created_at, "
            "a.login_id AS changed_by_login FROM document_versions v LEFT JOIN accounts a ON a.id = v.changed_by "
            "WHERE v.document_id = ANY(%s) ORDER BY v.document_id, v.version_no", (doc_ids,))
        out = {i: [] for i in doc_ids}
        for row in cur.fetchall():
            out[row["document_id"]].append(row)
        return out

    def audit_for(self, doc_ids: list[int]) -> list[dict]:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(
            "SELECT at, action, target_id, actor_kind, actor_login_id, detail FROM audit_log "
            "WHERE (target_type = 'document' AND target_id = ANY(%s) AND action = ANY(%s)) "
            "OR action = 'change_set.reverted' ORDER BY id", (doc_ids, list(_AUDIT_ACTIONS)))
        return cur.fetchall()

    def texts_for(self, hashes: list[str]) -> dict[str, str]:
        """본문 지문 -> 글. 지금 본문(document_texts)에서 먼저, 없으면 객체 저장소(차이 사슬을 푼다)에서 찾는다."""
        if not hashes:
            return {}
        out = {r["body_hash"]: r["markdown"] for r in self._q(
            "SELECT DISTINCT ON (body_hash) body_hash, markdown FROM document_texts WHERE body_hash = ANY(%s)",
            (list(hashes),)).fetchall()}
        store = ObjectStoreService(PgObjectRepository(self._c))
        for digest in hashes:
            if digest not in out:
                try:
                    out[digest] = store.get_text(digest)
                except KeyError:
                    pass
        missing = [h for h in hashes if h not in out]
        if missing:  # 객체로 옮기기 전 모양(스냅샷 안의 본문 글)이 남아 있으면
            expr = _SQL_HASH.format("snapshot->>'body_markdown'")
            for r in self._q(f"SELECT {expr} AS h, snapshot->>'body_markdown' AS body FROM document_versions "
                             f"WHERE jsonb_typeof(snapshot->'body_markdown') = 'string' AND {expr} = ANY(%s)",
                             (missing,)).fetchall():
                out[r["h"]] = r["body"]
        return out


class PgDiffStatsRepository:
    """`diff_stats`: (옛 지문, 새 지문, 울타리 벗김) -> (더해진 줄, 지워진 줄)."""

    def __init__(self, conn) -> None:
        self._c = conn

    def get_many(self, keys) -> dict:
        keys = list(keys)
        if not keys:
            return {}
        rows = self._c.execute(
            "SELECT s.old_hash, s.new_hash, s.code, s.added, s.removed FROM diff_stats s "
            "JOIN unnest(%s::text[], %s::text[], %s::boolean[]) AS k(o, n, c) "
            "ON s.old_hash = k.o AND s.new_hash = k.n AND s.code = k.c",
            ([k[0] for k in keys], [k[1] for k in keys], [bool(k[2]) for k in keys])).fetchall()
        return {(r[0], r[1], r[2]): (r[3], r[4]) for r in rows}

    def put_many(self, counts: dict) -> None:
        """이미 있는 키는 그대로 둔다(같은 쌍을 동시에 센 두 요청이 부딪혀도 된다)."""
        if not counts:
            return
        items = list(counts.items())
        self._c.execute(
            "INSERT INTO diff_stats (old_hash, new_hash, code, added, removed) "
            "SELECT * FROM unnest(%s::text[], %s::text[], %s::boolean[], %s::int[], %s::int[]) "
            "ON CONFLICT DO NOTHING",
            ([k[0] for k, _ in items], [k[1] for k, _ in items], [bool(k[2]) for k, _ in items],
             [v[0] for _, v in items], [v[1] for _, v in items]))

    def delete_orphans(self, empty_hash: str) -> int:
        """객체 저장소에도 지금 본문에도 없는 지문의 행을 지운다(정리 작업)."""
        def used(col: str, allow: str) -> str:
            return (f"({col} IN ({allow}) OR EXISTS (SELECT 1 FROM objects o WHERE o.hash = {col}) "
                    f"OR EXISTS (SELECT 1 FROM document_texts t WHERE t.body_hash = {col}))")
        new_ok, old_ok = used("s.new_hash", "%(e)s"), used("s.old_hash", "'', %(e)s")
        return self._c.execute(f"DELETE FROM diff_stats s WHERE NOT ({new_ok} AND {old_ok})",
                               {"e": empty_hash}).rowcount
