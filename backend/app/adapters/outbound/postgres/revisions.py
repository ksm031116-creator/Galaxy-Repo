"""새 버전 올리기(FR103)와 원본 파일 참조(FR108)에 쓰는 저장소."""

_REFERENCED = (
    "SELECT content_hash AS h FROM documents WHERE content_hash IS NOT NULL "
    "UNION SELECT snapshot->'original'->>'content_hash' FROM document_versions "
    "WHERE snapshot->'original'->>'content_hash' IS NOT NULL"
)


class PgRevisionRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def set_original(self, doc_id: int, content_hash: str, original_name: str, mime: str | None,
                     size_bytes: int) -> None:
        """자료의 원본을 새 파일로 바꾸고 다시 변환하도록 대기 상태로 둔다."""
        self._c.execute(
            "UPDATE documents SET content_hash = %s, original_name = %s, mime = %s, size_bytes = %s, "
            "status = 'queued', status_detail = NULL, updated_at = now(), row_version = row_version + 1 "
            "WHERE id = %s", (content_hash, original_name, mime, size_bytes, doc_id))

    def referenced_originals(self) -> set[str]:
        return {r[0] for r in self._c.execute(_REFERENCED).fetchall()}

    def original_is_referenced(self, sha256: str) -> bool:
        return self._c.execute(f"SELECT 1 FROM ({_REFERENCED}) t WHERE h = %s LIMIT 1", (sha256,)).fetchone() is not None

    def original_totals(self) -> dict:
        """원본 파일 수와 크기(자료가 가진 것 + 옛 변경이 가진 것, 지문이 같으면 하나)."""
        r = self._c.execute(
            "SELECT count(*), coalesce(sum(size), 0) FROM ("
            "SELECT h, max(size) AS size FROM ("
            " SELECT content_hash AS h, coalesce(size_bytes, 0) AS size FROM documents WHERE content_hash IS NOT NULL"
            " UNION ALL SELECT snapshot->'original'->>'content_hash', coalesce((snapshot->'original'->>'size_bytes')::bigint, 0)"
            " FROM document_versions WHERE snapshot->'original'->>'content_hash' IS NOT NULL) a GROUP BY h) b"
        ).fetchone()
        return {"files": int(r[0]), "bytes": int(r[1])}
