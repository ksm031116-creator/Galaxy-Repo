"""가져온 이력(FR114)의 표시 저장소: 변경마다 원래 시각과 메모."""
from datetime import datetime


class PgChangeMarkRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def add(self, doc_id: int, version_no: int, authored_at: datetime | None, note: str | None) -> None:
        self._c.execute(
            "INSERT INTO change_marks (document_id, version_no, authored_at, note) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (document_id, version_no) DO UPDATE SET authored_at = EXCLUDED.authored_at, note = EXCLUDED.note",
            (doc_id, version_no, authored_at, note))

    def for_documents(self, doc_ids: list[int]) -> dict[int, dict[int, dict]]:
        """자료 번호 -> {version_no: {authored_at, note}}. 표시가 없는 자료도 빈 딕셔너리로 들어 있다."""
        out: dict[int, dict[int, dict]] = {i: {} for i in doc_ids}
        rows = self._c.execute(
            "SELECT document_id, version_no, authored_at, note FROM change_marks WHERE document_id = ANY(%s)",
            (list(doc_ids),)).fetchall()
        for doc_id, version_no, authored_at, note in rows:
            out[doc_id][version_no] = {"authored_at": authored_at, "note": note}
        return out
