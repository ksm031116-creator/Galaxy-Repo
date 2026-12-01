"""버전 스냅샷의 본문을 객체 저장소로 옮기고 꺼내는 작은 서비스 (FR105).

스냅샷을 쓰는 모든 곳(고치기, AI 정리, 되돌리기, 변경 묶음 되돌리기)과 읽는 모든 곳(버전 목록·보기·되돌리기)이
이것 하나를 거친다. 저장된 스냅샷에는 `body_markdown` 대신 `body_hash` 가 있고, 꺼낼 때 본문을 다시 채워
API 응답은 이전과 같다.
"""
from psycopg.types.json import Jsonb

from app.adapters.outbound.postgres.objects import PgObjectRepository
from app.application.objects.store import ObjectStoreService


class SnapshotBodies:
    def __init__(self, conn) -> None:
        self._c = conn
        self.store = ObjectStoreService(PgObjectRepository(conn))

    def externalize(self, doc_id: int, snapshot: dict) -> dict:
        """본문이 있으면 객체로 저장하고 body_hash 로 바꾼 스냅샷을 돌려준다(원본 dict 는 건드리지 않는다)."""
        if not isinstance(snapshot.get("body_markdown"), str):
            return dict(snapshot)
        out = {k: v for k, v in snapshot.items() if k != "body_markdown"}
        out["body_hash"] = self.store.put_text(snapshot["body_markdown"], self._previous_hash(doc_id))
        return out

    def hydrate(self, snapshot: dict) -> dict:
        if "body_hash" not in snapshot:
            return snapshot
        out = {k: v for k, v in snapshot.items() if k != "body_hash"}
        out["body_markdown"] = self.store.get_text(snapshot["body_hash"])
        return out

    def _previous_hash(self, doc_id: int) -> str | None:
        row = self._c.execute(
            "SELECT snapshot->>'body_hash' FROM document_versions WHERE document_id = %s AND snapshot ? 'body_hash' "
            "ORDER BY version_no DESC LIMIT 1", (doc_id,)).fetchone()
        return row[0] if row else None

    def encode(self, doc_id: int, snapshot: dict) -> Jsonb:
        return Jsonb(self.externalize(doc_id, snapshot))
