"""documents, document_texts, document_versions 저장소 (PostgreSQL)."""
from __future__ import annotations

import json

from psycopg.rows import dict_row

from app.adapters.outbound.postgres.papers import PgPaperRepository
from app.adapters.outbound.postgres.snapshot_bodies import SnapshotBodies

_COLS = (
    "id, kind, original_name, source_url, content_hash, mime, size_bytes, title, summary, keywords, category_id, "
    "category_reason, category_by, title_locked, summary_locked, category_locked, status, status_detail, "
    "partial_summary, uploaded_by, row_version, deleted_at, purge_after, created_at, updated_at, category_root_id"
)
_UPDATABLE = {
    "title", "summary", "keywords", "category_id", "category_reason", "category_by", "title_locked", "summary_locked",
    "category_locked", "status", "status_detail", "partial_summary", "category_root_id",
}


class PgDocumentRepository:
    def __init__(self, conn) -> None:
        self._c = conn
        self._cat_cache: dict[int, dict | None] = {}

    def _q(self, sql: str, params=()):
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(sql, params)
        return cur

    def add(self, *, kind, original_name, source_url, content_hash, mime, size_bytes, title, uploaded_by) -> int | None:
        row = self._q(
            "INSERT INTO documents (kind, original_name, source_url, content_hash, mime, size_bytes, title, "
            "uploaded_by, category_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s, "
            "(SELECT id FROM categories WHERE description = 'uncategorized' AND created_by_kind = 'system' LIMIT 1)) "
            "ON CONFLICT (content_hash) DO NOTHING RETURNING id",
            (kind, original_name, source_url, content_hash, mime, size_bytes, title, uploaded_by),
        ).fetchone()
        return row["id"] if row else None

    def _category(self, category_id: int | None) -> dict | None:
        if category_id is None:
            return None
        if category_id not in self._cat_cache:
            rows = self._q(
                "WITH RECURSIVE up AS (SELECT id, parent_id, name, color_index, 0 AS lvl FROM categories WHERE id = %s "
                "UNION ALL SELECT c.id, c.parent_id, c.name, c.color_index, up.lvl + 1 FROM categories c "
                "JOIN up ON c.id = up.parent_id) SELECT * FROM up ORDER BY lvl DESC", (category_id,)).fetchall()
            if not rows:
                self._cat_cache[category_id] = None
            else:
                me = rows[-1]
                self._cat_cache[category_id] = {
                    "id": me["id"], "name": me["name"], "color_index": me["color_index"] or 0,
                    "path": [{"id": r["id"], "name": r["name"]} for r in rows],
                }
        return self._cat_cache[category_id]

    def _category_root(self, root_id: int | None) -> dict | None:
        """살아 있는(지워지지도 합쳐지지도 않은) 뿌리 카테고리의 {id, name, path}. 아니면 None."""
        if root_id is None:
            return None
        live = self._q("SELECT 1 FROM categories WHERE id = %s AND deleted_at IS NULL AND merged_into_id IS NULL",
                       (root_id,)).fetchone()
        cat = self._category(root_id) if live else None
        return {"id": cat["id"], "name": cat["name"], "path": cat["path"]} if cat else None

    def _login(self, account_id: int | None) -> dict | None:
        if account_id is None:
            return None
        r = self._q("SELECT id, login_id FROM accounts WHERE id = %s", (account_id,)).fetchone()
        return {"id": r["id"], "login_id": r["login_id"]} if r else {"id": account_id, "login_id": None}

    def _decorate(self, row: dict, with_text: bool) -> dict:
        row["category"] = self._category(row["category_id"])
        row["uploader"] = self._login(row["uploaded_by"])
        if with_text:
            row["category_root"] = self._category_root(row["category_root_id"])
            t = self._q("SELECT markdown, converter, quality_note FROM document_texts WHERE document_id = %s",
                        (row["id"],)).fetchone() or {}
            row["markdown"], row["converter"], row["quality_note"] = (
                t.get("markdown"), t.get("converter"), t.get("quality_note"))
            row["paper"] = PgPaperRepository(self._c).get(row["id"])
        return row

    def find_by_hash(self, content_hash: str) -> dict | None:
        row = self._q(f"SELECT {_COLS} FROM documents WHERE content_hash = %s", (content_hash,)).fetchone()
        return self._decorate(row, False) if row else None

    def get(self, doc_id: int, include_deleted: bool = False, for_update: bool = False) -> dict | None:
        sql = f"SELECT {_COLS} FROM documents WHERE id = %s" + ("" if include_deleted else " AND deleted_at IS NULL")
        if for_update:
            sql += " FOR UPDATE"
        row = self._q(sql, (doc_id,)).fetchone()
        return self._decorate(row, True) if row else None

    @staticmethod
    def _where(category_id, status, kind) -> tuple[str, list]:
        conds, params = ["deleted_at IS NULL"], []
        for col, val in (("category_id", category_id), ("status", status), ("kind", kind)):
            if isinstance(val, (list, tuple)):  # 카테고리와 그 아래 카테고리들
                conds.append(f"{col} = ANY(%s)")
                params.append(list(val))
            elif val is not None and val != "":
                conds.append(f"{col} = %s")
                params.append(val)
        return " AND ".join(conds), params

    def list(self, *, category_id=None, status=None, kind=None, limit=50, after_id=None) -> list[dict]:
        where, params = self._where(category_id, status, kind)
        if after_id is not None:
            where += " AND id < %s"
            params.append(after_id)
        rows = self._q(f"SELECT {_COLS} FROM documents WHERE {where} ORDER BY id DESC LIMIT %s",
                       (*params, limit)).fetchall()
        return [self._decorate(r, False) for r in rows]

    def count(self, *, category_id=None, status=None, kind=None) -> int:
        where, params = self._where(category_id, status, kind)
        return self._q(f"SELECT count(*) AS n FROM documents WHERE {where}", params).fetchone()["n"]

    def update(self, doc_id: int, fields: dict, *, bump_version: bool = False) -> None:
        unknown = set(fields) - _UPDATABLE
        if unknown:
            raise ValueError(f"cannot update: {sorted(unknown)}")
        sets = [f"{k} = %s" for k in fields] + ["updated_at = now()"]
        if bump_version:
            sets.append("row_version = row_version + 1")
        self._c.execute(f"UPDATE documents SET {', '.join(sets)} WHERE id = %s", (*fields.values(), doc_id))

    def soft_delete(self, doc_id: int, deleted_by: int | None, days: int) -> None:
        self._c.execute(
            "UPDATE documents SET deleted_at = now(), deleted_by = %s, purge_after = now() + make_interval(days => %s), "
            "updated_at = now() WHERE id = %s", (deleted_by, days, doc_id))

    def due_for_purge(self) -> list[dict]:
        return self._q(
            "SELECT id, kind, original_name, title, content_hash FROM documents "
            "WHERE deleted_at IS NOT NULL AND purge_after <= now()").fetchall()

    def delete_permanently(self, doc_id: int) -> None:
        self._c.execute("DELETE FROM documents WHERE id = %s", (doc_id,))

    def counts(self) -> dict:
        r = self._q(
            "SELECT count(*) AS total, "
            "count(*) FILTER (WHERE status IN ('queued','converting','indexing','analyzing','waiting_ai')) AS processing, "
            "count(*) FILTER (WHERE status IN ('convert_failed','ai_failed')) AS failed "
            "FROM documents WHERE deleted_at IS NULL").fetchone()
        return {"total": r["total"], "processing": r["processing"], "failed": r["failed"]}


class PgDocumentTextRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def get(self, doc_id: int) -> dict | None:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute("SELECT markdown, converter, quality_note FROM document_texts WHERE document_id = %s", (doc_id,))
        return cur.fetchone()

    def upsert(self, doc_id: int, markdown: str, converter: str | None, quality_note: str | None) -> None:
        self._c.execute(
            "INSERT INTO document_texts (document_id, markdown, converter, quality_note) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT (document_id) DO UPDATE SET markdown = EXCLUDED.markdown, converter = EXCLUDED.converter, "
            "quality_note = EXCLUDED.quality_note", (doc_id, markdown, converter, quality_note))


class PgDocumentVersionRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def add_snapshot(self, doc_id: int, snapshot: dict, changed_by_kind: str, changed_by: int | None) -> int:
        row = self._c.execute(
            "INSERT INTO document_versions (document_id, version_no, snapshot, changed_by_kind, changed_by) "
            "SELECT %s, COALESCE(MAX(version_no), 0) + 1, %s::jsonb, %s, %s FROM document_versions "
            "WHERE document_id = %s RETURNING version_no",
            (doc_id, json.dumps(SnapshotBodies(self._c).externalize(doc_id, snapshot), ensure_ascii=False), changed_by_kind,
             changed_by, doc_id)).fetchone()
        return row[0]
