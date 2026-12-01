"""`objects` 표 저장소 (FR105). 내용 지문이 기본 키다."""
from psycopg.rows import dict_row

from app.application.ports.objects import ObjectRow

_GC_LOCK_KEY = 7_342_105


class PgObjectRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def get(self, hash: str) -> ObjectRow | None:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute("SELECT hash, kind, raw_size, stored_size, encoding, base_hash, depth, data, ref_count "
                    "FROM objects WHERE hash = %s", (hash,))
        r = cur.fetchone()
        return ObjectRow(**{**r, "data": bytes(r["data"])}) if r else None

    def insert(self, row: ObjectRow) -> None:
        self._c.execute(
            "INSERT INTO objects (hash, kind, raw_size, stored_size, encoding, base_hash, depth, data, ref_count) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (row.hash, row.kind, row.raw_size, row.stored_size, row.encoding, row.base_hash, row.depth, row.data,
             row.ref_count))

    def add_ref(self, hash: str) -> None:
        self._c.execute("UPDATE objects SET ref_count = ref_count + 1 WHERE hash = %s", (hash,))

    def count_dedup(self) -> None:
        self._c.execute("INSERT INTO object_stats (name, value) VALUES ('deduplicated', 1) "
                        "ON CONFLICT (name) DO UPDATE SET value = object_stats.value + 1")

    def stats(self) -> dict:
        r = self._c.execute(
            "SELECT count(*), count(*) FILTER (WHERE encoding = 'zlib'), count(*) FILTER (WHERE encoding = 'delta'), "
            "coalesce(sum(raw_size * ref_count), 0), coalesce(sum(stored_size), 0) FROM objects WHERE kind = 'text'"
        ).fetchone()
        dedup = self._c.execute("SELECT value FROM object_stats WHERE name = 'deduplicated'").fetchone()
        return {"objects": int(r[0]), "full_objects": int(r[1]), "delta_objects": int(r[2]),
                "raw_bytes": int(r[3]), "stored_bytes": int(r[4]), "deduplicated": int(dedup[0]) if dedup else 0}

    def lock_for_gc(self) -> None:
        # 쓰는 쪽(INSERT/UPDATE)이 끝나기를 기다리고, 정리가 끝날 때까지 새로 쓰는 쪽을 막는다
        self._c.execute("LOCK TABLE objects IN SHARE ROW EXCLUSIVE MODE")

    def recount_refs(self) -> None:
        self._c.execute(
            "UPDATE objects o SET ref_count = (SELECT count(*) FROM document_versions v "
            "WHERE v.snapshot->>'body_hash' = o.hash)")

    def delete_unreferenced_once(self) -> int:
        return self._c.execute(
            "DELETE FROM objects o WHERE o.ref_count = 0 AND NOT EXISTS "
            "(SELECT 1 FROM objects d WHERE d.base_hash = o.hash)").rowcount
