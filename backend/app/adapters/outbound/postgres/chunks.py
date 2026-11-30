"""chunks + chunk_embeddings 저장소. 지우고 다시 넣는다(설계 §5.1-6)."""


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


class PgChunkRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def _insert(self, doc_id: int, rec, model: str) -> None:
        row = self._c.execute(
            "INSERT INTO chunks (document_id, ord, heading_path, text, bigrams) VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (doc_id, rec.ord, rec.heading_path, rec.text, rec.bigrams)).fetchone()
        if rec.embedding:
            self._c.execute(
                "INSERT INTO chunk_embeddings (chunk_id, model, dim, embedding) VALUES (%s,%s,%s,%s::vector)",
                (row[0], model, len(rec.embedding), vector_literal(rec.embedding)))

    def replace_all(self, doc_id: int, records, model: str, doc_embedding: list[float] | None) -> None:
        self._c.execute("DELETE FROM chunks WHERE document_id = %s", (doc_id,))  # 임베딩은 연쇄로 지워진다
        for rec in records:
            self._insert(doc_id, rec, model)
        if doc_embedding:
            self._c.execute(
                "UPDATE documents SET doc_embedding = %s::vector, doc_embedding_model = %s WHERE id = %s",
                (vector_literal(doc_embedding), model, doc_id))
        else:
            self._c.execute("UPDATE documents SET doc_embedding = NULL, doc_embedding_model = NULL WHERE id = %s",
                            (doc_id,))

    def replace_meta(self, doc_id: int, record, model: str) -> None:
        self._c.execute("DELETE FROM chunks WHERE document_id = %s AND ord = 0", (doc_id,))
        self._insert(doc_id, record, model)
