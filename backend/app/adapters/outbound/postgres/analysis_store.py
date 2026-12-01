"""AnalysisStore의 PostgreSQL 구현. 1단계 표(설계 §4.1)에 SQL을 바로 쓴다.

다른 작업 줄의 저장소(documents, audit, ...)와 겹치지 않도록 AI 정리에 필요한 것만 둔다.
"""
from collections.abc import Mapping

from psycopg import sql
from psycopg.types.json import Jsonb

from app.adapters.outbound.postgres.search_index import UNCATEGORIZED_ID_SQL
from app.adapters.outbound.postgres.snapshot_bodies import SnapshotBodies
from app.application.ports.analysis_store import AnalysisDocument, AuditEntry, CategoryInfo

CATEGORY_LOCK_KEY = 7_342_001  # 카테고리 자리 번호를 나눠 줄 때 쓰는 잠금 번호
WRITABLE_FIELDS = frozenset(
    {"title", "summary", "keywords", "category_id", "category_reason", "category_by", "partial_summary"}
)
SAMPLE_TITLES = 5


def _floats(text: str | None) -> tuple[float, ...] | None:
    if not text:
        return None
    body = text.strip().strip("[]")
    return tuple(float(v) for v in body.split(",")) if body else None


class PgAnalysisStore:
    def __init__(self, conn) -> None:
        self._conn = conn

    # --- 자료 ---

    def load_document(self, document_id: int, for_update: bool = False) -> AnalysisDocument | None:
        row = self._conn.execute(
            "SELECT d.id, d.kind, d.original_name, d.title, d.summary, d.keywords, d.category_id, d.category_reason,"
            " d.title_locked, d.summary_locked, d.category_locked, d.status, d.status_detail, d.partial_summary,"
            " d.row_version, d.deleted_at IS NOT NULL, t.markdown, d.doc_embedding::text, d.uploaded_by,"
            " d.category_root_id"
            " FROM documents d LEFT JOIN document_texts t ON t.document_id = d.id WHERE d.id = %s"
            + (" FOR UPDATE OF d" if for_update else ""),
            (document_id,),
        ).fetchone()
        if row is None:
            return None
        return AnalysisDocument(
            id=row[0], kind=row[1], original_name=row[2], title=row[3], summary=row[4],
            keywords=tuple(row[5] or ()), category_id=row[6], category_reason=row[7], title_locked=row[8],
            summary_locked=row[9], category_locked=row[10], status=row[11], status_detail=row[12],
            partial_summary=row[13], row_version=row[14], deleted=row[15], markdown=row[16],
            embedding=_floats(row[17]), uploaded_by=row[18], category_root_id=row[19],
        )

    def write_analysis(self, document_id: int, changes: Mapping[str, object], status: str,
                       status_detail: str | None) -> int:
        unknown = set(changes) - WRITABLE_FIELDS
        if unknown:
            raise ValueError(f"not writable: {sorted(unknown)}")
        sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in changes]
        sets += [sql.SQL("status = %s"), sql.SQL("status_detail = %s"),
                 sql.SQL("row_version = row_version + 1"), sql.SQL("updated_at = now()")]
        query = sql.SQL("UPDATE documents SET {} WHERE id = %s RETURNING row_version").format(sql.SQL(", ").join(sets))
        params = [list(v) if k == "keywords" else v for k, v in changes.items()]
        return self._conn.execute(query, [*params, status, status_detail, document_id]).fetchone()[0]

    def set_status(self, document_id: int, status: str, status_detail: str | None) -> None:
        self._conn.execute(
            "UPDATE documents SET status = %s, status_detail = %s, updated_at = now() WHERE id = %s",
            (status, status_detail, document_id),
        )

    def add_version(self, document_id: int, snapshot: Mapping, changed_by_kind: str, changed_by: int | None,
                    change_set_id: int | None) -> None:
        self._conn.execute(
            "INSERT INTO document_versions (document_id, version_no, snapshot, changed_by_kind, changed_by,"
            " change_set_id)"
            " SELECT %s, coalesce(max(version_no), 0) + 1, %s, %s, %s, %s FROM document_versions WHERE document_id = %s",
            (document_id, SnapshotBodies(self._conn).encode(document_id, dict(snapshot)), changed_by_kind, changed_by, change_set_id, document_id),
        )

    # --- 카테고리 ---

    def active_categories(self, with_stats: bool = False) -> list[CategoryInfo]:
        stats = (
            ", (SELECT count(*) FROM documents d WHERE coalesce(d.category_id, u.id) = c.id AND d.deleted_at IS NULL)"
            ", ARRAY(SELECT coalesce(d.title, d.original_name, '') FROM documents d"
            "   WHERE coalesce(d.category_id, u.id) = c.id AND d.deleted_at IS NULL ORDER BY d.id DESC"
            f"   LIMIT {SAMPLE_TITLES})"
            if with_stats else ", 0, ARRAY[]::text[]"
        )
        rows = self._conn.execute(
            "SELECT c.id, c.name, c.description, c.slot_index, c.center_x, c.center_y, c.center_z, c.color_index,"
            " c.id = u.id" + stats + ", c.parent_id, c.depth" +
            f" FROM categories c CROSS JOIN (SELECT {UNCATEGORIZED_ID_SQL} AS id) u"
            " WHERE c.deleted_at IS NULL AND c.merged_into_id IS NULL ORDER BY c.id"
        ).fetchall()
        out = []
        for r in rows:
            center = (r[4], r[5], r[6]) if r[4] is not None else None
            out.append(CategoryInfo(r[0], r[1], r[2], r[3], center, r[7], bool(r[8]), int(r[9]), tuple(r[10] or ()),
                                    r[11], r[12] or 1))
        return out

    def lock_categories(self) -> None:
        self._conn.execute("SELECT pg_advisory_xact_lock(%s)", (CATEGORY_LOCK_KEY,))

    def next_slot_index(self) -> int:
        return self._conn.execute("SELECT coalesce(max(slot_index), 0) + 1 FROM categories").fetchone()[0]

    def create_category(self, name: str, description: str | None, slot_index: int, center,
                        color_index: int, parent_id: int | None = None, depth: int = 1) -> int | None:
        """자리 번호가 이미 쓰였으면(겹칠 수 없음, 0011) 만들지 않고 None."""
        row = self._conn.execute(
            "INSERT INTO categories (name, description, depth, is_new, created_by_kind, slot_index,"
            " center_x, center_y, center_z, color_index, parent_id) VALUES (%s, %s, %s, true, 'ai', %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT DO NOTHING RETURNING id",
            (name, description, depth, slot_index, center[0], center[1], center[2], color_index, parent_id),
        ).fetchone()
        return row[0] if row else None

    def rename_category(self, category_id: int, name: str) -> None:
        self._conn.execute("UPDATE categories SET name = %s WHERE id = %s", (name, category_id))

    def mark_merged(self, category_id: int, into_id: int) -> None:
        self._conn.execute("UPDATE categories SET merged_into_id = %s WHERE id = %s", (into_id, category_id))

    def move_category_documents(self, from_id: int, to_id: int) -> list[tuple[int, str | None]]:
        rows = self._conn.execute(
            "UPDATE documents SET category_id = %s, category_by = 'ai', row_version = row_version + 1,"
            " updated_at = now() WHERE category_id = %s AND NOT category_locked RETURNING id, title",
            (to_id, from_id),
        ).fetchall()
        return sorted((r[0], r[1]) for r in rows)

    def count_locked_documents(self, category_id: int) -> int:
        return self._conn.execute(
            "SELECT count(*) FROM documents WHERE category_id = %s AND category_locked AND deleted_at IS NULL",
            (category_id,),
        ).fetchone()[0]

    def document_roots_in(self, category_id: int) -> dict[int, int]:
        rows = self._conn.execute(
            "SELECT id, category_root_id FROM documents WHERE category_id = %s AND category_root_id IS NOT NULL"
            " AND deleted_at IS NULL AND NOT category_locked", (category_id,),
        ).fetchall()
        return {r[0]: r[1] for r in rows}

    def category_roots_in_use(self) -> set[int]:
        rows = self._conn.execute(
            "SELECT DISTINCT category_root_id FROM documents WHERE category_root_id IS NOT NULL AND deleted_at IS NULL"
        ).fetchall()
        return {r[0] for r in rows}

    def list_category_documents(self, category_id: int, limit: int) -> list[tuple[int, str]]:
        rows = self._conn.execute(
            "SELECT id, coalesce(title, original_name, '') FROM documents WHERE category_id = %s"
            " AND deleted_at IS NULL AND NOT category_locked ORDER BY id DESC LIMIT %s", (category_id, limit),
        ).fetchall()
        return [(r[0], r[1]) for r in rows]

    def move_documents(self, document_ids: list[int], from_id: int, to_id: int) -> list[tuple[int, str | None]]:
        rows = self._conn.execute(
            "UPDATE documents SET category_id = %s, category_by = 'ai', row_version = row_version + 1,"
            " updated_at = now() WHERE id = ANY(%s) AND category_id = %s AND NOT category_locked"
            " AND deleted_at IS NULL RETURNING id, title", (to_id, list(document_ids), from_id),
        ).fetchall()
        return sorted((r[0], r[1]) for r in rows)

    # --- 별 자리 ---

    def star_exists(self, document_id: int) -> bool:
        return self._conn.execute(
            "SELECT EXISTS (SELECT 1 FROM star_positions WHERE document_id = %s)", (document_id,)
        ).fetchone()[0]

    def category_document_count(self, category_id: int) -> int:
        return self._conn.execute(
            "SELECT count(*) FROM documents WHERE category_id = %s AND deleted_at IS NULL", (category_id,)
        ).fetchone()[0]

    def insert_star(self, document_id: int, position) -> bool:
        cur = self._conn.execute(
            "INSERT INTO star_positions (document_id, x, y, z, layout_version)"
            " VALUES (%s, %s, %s, %s, (SELECT coalesce(max(layout_version), 1) FROM star_positions))"
            " ON CONFLICT (document_id) DO NOTHING",
            (document_id, position[0], position[1], position[2]),
        )
        return cur.rowcount == 1

    # --- 기록 ---

    def create_change_set(self, kind: str, actor_kind: str, requested_by: int | None, job_id: int | None,
                          summary: str) -> int:
        return self._conn.execute(
            "INSERT INTO change_sets (kind, actor_kind, requested_by, job_id, summary) VALUES (%s, %s, %s, %s, %s)"
            " RETURNING id",
            (kind, actor_kind, requested_by, job_id, summary),
        ).fetchone()[0]

    def add_change_item(self, change_set_id: int, target_type: str, target_id: int, field: str,
                        before: object, after: object) -> None:
        self._conn.execute(
            "INSERT INTO change_items (change_set_id, target_type, target_id, field, before, after)"
            " VALUES (%s, %s, %s, %s, %s, %s)",
            (change_set_id, target_type, target_id, field, Jsonb(before), Jsonb(after)),
        )

    def record_usage(self, job_id: int | None, account_id: int | None, purpose: str, model: str | None,
                     input_tokens: int, output_tokens: int, duration_ms: int, estimated: bool,
                     at=None) -> None:
        self._conn.execute(
            "INSERT INTO ai_usage (job_id, account_id, purpose, model, input_tokens, output_tokens,"
            " counted_tokens, duration_ms, estimated, at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,"
            " coalesce(%s, now()))",
            (job_id, account_id, purpose, model, input_tokens, output_tokens, input_tokens + output_tokens,
             duration_ms, estimated, at),
        )

    def append_audit(self, entry: AuditEntry) -> None:
        self._conn.execute(
            "INSERT INTO audit_log (actor_kind, actor_account_id, actor_login_id, on_behalf_of, action,"
            " target_type, target_id, target_title, detail, change_set_id)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (entry.actor_kind, entry.actor_account_id, entry.actor_login_id, entry.on_behalf_of, entry.action,
             entry.target_type, entry.target_id, entry.target_title, Jsonb(dict(entry.detail)),
             entry.change_set_id),
        )

    def account_login(self, account_id: int | None) -> str | None:
        if account_id is None:
            return None
        row = self._conn.execute("SELECT login_id FROM accounts WHERE id = %s", (account_id,)).fetchone()
        return row[0] if row else None

    # --- 설정 ---

    def get_setting(self, key: str, default: object = None) -> object:
        row = self._conn.execute("SELECT value FROM app_settings WHERE key = %s", (key,)).fetchone()
        return default if row is None else row[0]

    def set_setting(self, key: str, value: object) -> None:
        self._conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (%s, %s)"
            " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            (key, Jsonb(value)),
        )

    def delete_setting(self, key: str) -> None:
        self._conn.execute("DELETE FROM app_settings WHERE key = %s", (key,))

    def increment_counter(self, key: str) -> int:
        row = self._conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (%s, '1'::jsonb) ON CONFLICT (key) DO UPDATE"
            " SET value = to_jsonb(coalesce((app_settings.value #>> '{}')::int, 0) + 1), updated_at = now()"
            " RETURNING value",
            (key,),
        ).fetchone()
        return int(row[0])
