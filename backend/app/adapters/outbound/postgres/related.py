"""관련 자료용 문서 단위 유사도(FR33). 저장된 문서 숫자(현재 모델 것) 또는 현재 모델 조각 숫자의 평균을 쓴다."""
from psycopg.rows import dict_row

_VECS = (
    "SELECT d.id, COALESCE(CASE WHEN d.doc_embedding_model = %(m)s THEN d.doc_embedding END, "
    "(SELECT avg(ce.embedding) FROM chunks c JOIN chunk_embeddings ce ON ce.chunk_id = c.id AND ce.model = %(m)s "
    "WHERE c.document_id = d.id)) AS v FROM documents d WHERE d.deleted_at IS NULL"
)


class PgRelatedRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def scores(self, doc_id: int, model: str, min_score: float) -> dict[int, float] | None:
        """{다른 자료 번호: 코사인 유사도}(min_score 이상만). 이 자료에 숫자가 없으면 None."""
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(f"WITH vecs AS ({_VECS}) SELECT b.id, 1 - (a.v <=> b.v) AS score FROM vecs a JOIN vecs b "
                    "ON b.id <> a.id AND b.v IS NOT NULL WHERE a.id = %(id)s AND a.v IS NOT NULL "
                    "AND vector_dims(a.v) = vector_dims(b.v) AND 1 - (a.v <=> b.v) >= %(t)s",
                    {"m": model, "id": doc_id, "t": min_score})
        rows = cur.fetchall()
        if rows:
            return {r["id"]: float(r["score"]) for r in rows}
        cur.execute(f"WITH vecs AS ({_VECS}) SELECT 1 FROM vecs WHERE id = %(id)s AND v IS NOT NULL",
                    {"m": model, "id": doc_id})
        return {} if cur.fetchone() else None
