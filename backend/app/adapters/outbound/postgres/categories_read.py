"""카테고리·별 자리 읽기 저장소와 설정 저장소(app_settings)."""
import json
from datetime import datetime, timezone

from psycopg.rows import dict_row


class PgCategoriesReadRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def _q(self, sql, params=()):
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(sql, params)
        return cur

    def exists(self, category_id: int) -> bool:
        return self._q("SELECT 1 FROM categories WHERE id = %s AND deleted_at IS NULL", (category_id,)).fetchone() is not None

    def list_with_counts(self) -> list[dict]:
        return self._q(
            "SELECT c.id, c.parent_id, c.name, c.description, c.depth, c.color_index, c.is_new, "
            "c.center_x, c.center_y, c.center_z, "
            "(c.description = 'uncategorized' AND c.created_by_kind = 'system') AS is_uncategorized, "
            "(SELECT count(*) FROM documents d WHERE d.category_id = c.id AND d.deleted_at IS NULL) AS document_count "
            "FROM categories c WHERE c.deleted_at IS NULL ORDER BY c.id").fetchall()

    def star_rows(self) -> list[dict]:
        return self._q(
            "SELECT d.id AS document_id, d.title, d.category_id, d.status, d.created_at, "
            # 별이 태어난 때(FR119): 가져온 자료의 가장 이른 원래 작성 시각, 없으면 저장한 시각
            "coalesce((SELECT min(m.authored_at) FROM change_marks m WHERE m.document_id = d.id), d.created_at)"
            " AS born_at, "
            "s.x, s.y, s.z, s.layout_version FROM documents d LEFT JOIN star_positions s ON s.document_id = d.id "
            "WHERE d.deleted_at IS NULL ORDER BY d.id").fetchall()


class PgSettingsReadRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def get(self, key: str):
        row = self._c.execute("SELECT value FROM app_settings WHERE key = %s", (key,)).fetchone()
        return row[0] if row else None

    def set(self, key: str, value) -> None:
        self._c.execute(
            "INSERT INTO app_settings (key, value) VALUES (%s, %s::jsonb) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (key, json.dumps(value)))

    def clear_if_past(self, key: str) -> None:
        """값이 지난 ISO 시각이면 지운다. 시각이 아니면 건드리지 않는다."""
        row = self.get(key)
        if not isinstance(row, str):
            return
        try:
            when = datetime.fromisoformat(row.replace("Z", "+00:00"))
        except ValueError:
            return
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if when <= datetime.now(timezone.utc):
            self._c.execute("DELETE FROM app_settings WHERE key = %s", (key,))
