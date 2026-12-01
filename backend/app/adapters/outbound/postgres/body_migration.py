"""옛 스키마의 버전 스냅샷(본문이 JSON 안에 들어 있다)을 객체 저장소로 옮긴다. 여러 번 돌려도 결과가 같다.

마이그레이션 0013 이 쓰고, 시험도 직접 부른다. 이미 `body_hash` 로 바뀐 스냅샷은 건드리지 않는다.
"""
from psycopg.types.json import Jsonb

from app.adapters.outbound.postgres.objects import PgObjectRepository
from app.application.objects.store import ObjectStoreService


def move_inline_bodies(conn) -> int:
    store = ObjectStoreService(PgObjectRepository(conn))
    rows = conn.execute(
        "SELECT id, document_id, snapshot FROM document_versions WHERE snapshot ? 'body_markdown' "
        "ORDER BY document_id, version_no").fetchall()
    previous: dict[int, str] = {}
    moved = 0
    for vid, doc_id, snap in rows:
        body = snap.get("body_markdown")
        rest = {k: v for k, v in snap.items() if k != "body_markdown"}
        if isinstance(body, str):
            rest["body_hash"] = store.put_text(body, previous.get(doc_id))
            previous[doc_id] = rest["body_hash"]
        conn.execute("UPDATE document_versions SET snapshot = %s WHERE id = %s", (Jsonb(rest), vid))
        moved += 1
    conn.execute("UPDATE objects o SET ref_count = (SELECT count(*) FROM document_versions v "
                 "WHERE v.snapshot->>'body_hash' = o.hash)")
    return moved


def inline_bodies_again(conn) -> int:
    """downgrade: 객체에서 본문을 꺼내 스냅샷 안으로 되돌린다."""
    store = ObjectStoreService(PgObjectRepository(conn))
    rows = conn.execute("SELECT id, snapshot FROM document_versions WHERE snapshot ? 'body_hash'").fetchall()
    for vid, snap in rows:
        out = {k: v for k, v in snap.items() if k != "body_hash"}
        out["body_markdown"] = store.get_text(snap["body_hash"])
        conn.execute("UPDATE document_versions SET snapshot = %s WHERE id = %s", (Jsonb(out), vid))
    return len(rows)
