"""LayoutStore의 PostgreSQL 구현: 다시 배치할 때 카테고리 중심과 별 자리를 한 묶음으로 다시 쓴다."""
from collections.abc import Mapping

from app.adapters.outbound.postgres.analysis_store import CATEGORY_LOCK_KEY, _floats
from app.adapters.outbound.postgres.search_index import UNCATEGORIZED_ID_SQL
from app.domain.relayout import PlacedCategory, StarInput


class PgLayoutStore:
    def __init__(self, conn) -> None:
        self._conn = conn

    def category_counts(self) -> dict[int, int]:
        rows = self._conn.execute(
            "SELECT c.id, (SELECT count(*) FROM documents d WHERE d.category_id = c.id AND d.deleted_at IS NULL)"
            " FROM categories c WHERE c.deleted_at IS NULL AND c.merged_into_id IS NULL"
        ).fetchall()
        return {r[0]: int(r[1]) for r in rows}

    def category_parents(self) -> dict[int, int | None]:
        rows = self._conn.execute(
            "SELECT id, parent_id FROM categories WHERE deleted_at IS NULL AND merged_into_id IS NULL").fetchall()
        return {r[0]: r[1] for r in rows}

    def uncategorized_id(self) -> int | None:
        row = self._conn.execute(f"SELECT {UNCATEGORIZED_ID_SQL}").fetchone()
        return row[0] if row else None

    def placed_stars(self) -> list[StarInput]:
        rows = self._conn.execute(
            # 이미 자리가 있는 별에 더해, AI 정리 없이 끝난 자료(가져오기의 analyze=false)도 자리를 받는다
            "SELECT d.id, d.category_id, d.doc_embedding::text FROM documents d"
            " LEFT JOIN star_positions s ON s.document_id = d.id"
            " WHERE s.document_id IS NOT NULL OR (d.deleted_at IS NULL AND d.status = 'done') ORDER BY d.id"
        ).fetchall()
        return [StarInput(r[0], r[1], _floats(r[2])) for r in rows]

    def next_layout_version(self) -> int:
        return self._conn.execute("SELECT coalesce(max(layout_version), 1) + 1 FROM star_positions").fetchone()[0]

    def apply(self, categories: Mapping[int, PlacedCategory], stars: Mapping, layout_version: int) -> None:
        self._conn.execute("SELECT pg_advisory_xact_lock(%s)", (CATEGORY_LOCK_KEY,))
        # 자리 번호는 겹칠 수 없으므로 전부 비우고 살아 있는 카테고리에만 다시 준다.
        # 합쳐진 카테고리는 번호를 잃는다(보조 중심은 다시 배치하면 없어진다, §9.1-9).
        self._conn.execute("UPDATE categories SET slot_index = NULL WHERE slot_index IS NOT NULL")
        for cid, p in categories.items():
            self._conn.execute(
                "UPDATE categories SET slot_index = %s, center_x = %s, center_y = %s, center_z = %s WHERE id = %s",
                (p.slot_index, p.center[0], p.center[1], p.center[2], cid))
        for doc_id, (x, y, z) in stars.items():
            self._conn.execute(
                "INSERT INTO star_positions (document_id, x, y, z, layout_version) VALUES (%s, %s, %s, %s, %s)"
                " ON CONFLICT (document_id) DO UPDATE SET x = EXCLUDED.x, y = EXCLUDED.y, z = EXCLUDED.z,"
                " layout_version = EXCLUDED.layout_version",
                (doc_id, x, y, z, layout_version))
