"""SearchIndex의 PostgreSQL 구현 (설계 §4.3, §8). GIN으로 후보를 고르고 pgvector로 가까운 조각을 찾는다.

점수(keyword_score)는 여기서 매기지 않는다. 후보 순서만 "겹친 idf 합"으로 정한다.
"""
from collections.abc import Mapping, Sequence

from app.application.ports.search_index import CategoryRef, DocumentCard, IndexedChunk, SearchFilters

UNCATEGORIZED_ID_SQL = (
    "(SELECT id FROM categories WHERE created_by_kind = 'system' AND parent_id IS NULL ORDER BY id LIMIT 1)"
)
_FILTERS = (
    " AND d.deleted_at IS NULL"
    f" AND (%(cat)s::bigint IS NULL OR coalesce(d.category_id, {UNCATEGORIZED_ID_SQL}) = %(cat)s)"
    " AND (%(kind)s::text IS NULL OR d.kind = %(kind)s)"
)
_CHUNK_COLS = "c.id, c.document_id, c.ord, c.text, c.heading_path, c.bigrams"


def vector_literal(values: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


def _chunk(row) -> IndexedChunk:
    return IndexedChunk(row[0], row[1], row[2], row[3], row[4] or None, tuple(row[5] or ()))


class PgSearchIndex:
    def __init__(self, conn) -> None:
        self._conn = conn

    def total_chunks(self) -> int:
        return self._conn.execute("SELECT count(*) FROM chunks").fetchone()[0]

    def document_frequencies(self, bigrams: Sequence[str]) -> dict[str, int]:
        if not bigrams:
            return {}
        rows = self._conn.execute(
            "SELECT g, (SELECT count(*) FROM chunks WHERE bigrams @> ARRAY[g]) FROM unnest(%s::text[]) AS g",
            (list(bigrams),),
        ).fetchall()
        return {g: n for g, n in rows}

    def keyword_candidates(self, weights: Mapping[str, float], filters: SearchFilters, limit: int) -> list[IndexedChunk]:
        if not weights:
            return []
        grams = list(weights)
        params = {
            "g": grams,
            "w": [float(weights[g]) for g in grams],
            "cat": filters.category_id,
            "kind": filters.kind,
            "limit": limit,
        }
        rows = self._conn.execute(
            f"SELECT {_CHUNK_COLS},"
            " (SELECT coalesce(sum(q.w), 0) FROM unnest(%(g)s::text[], %(w)s::float8[]) AS q(g, w)"
            "   WHERE q.g = ANY(c.bigrams)) AS s"
            " FROM chunks c JOIN documents d ON d.id = c.document_id"
            " WHERE c.bigrams && %(g)s::text[]" + _FILTERS +
            " ORDER BY s DESC, c.id LIMIT %(limit)s",
            params,
        ).fetchall()
        return [_chunk(r) for r in rows]

    def _default_model(self, dim: int) -> str | None:
        row = self._conn.execute(
            "SELECT model FROM chunk_embeddings WHERE dim = %s GROUP BY model ORDER BY count(*) DESC, model LIMIT 1",
            (dim,),
        ).fetchone()
        return row[0] if row else None

    def nearest_chunks(
        self, vector: Sequence[float], model: str | None, filters: SearchFilters, limit: int
    ) -> list[tuple[IndexedChunk, float]]:
        if not vector:
            return []
        dim = len(vector)
        model = model or self._default_model(dim)
        if model is None:
            return []
        params = {"v": vector_literal(vector), "model": model, "dim": dim,
                  "cat": filters.category_id, "kind": filters.kind, "limit": limit}
        rows = self._conn.execute(
            f"SELECT {_CHUNK_COLS}, 1 - (e.embedding <=> %(v)s::vector) AS sim"
            " FROM chunk_embeddings e JOIN chunks c ON c.id = e.chunk_id JOIN documents d ON d.id = c.document_id"
            " WHERE e.model = %(model)s AND e.dim = %(dim)s" + _FILTERS +
            " ORDER BY e.embedding <=> %(v)s::vector, c.id LIMIT %(limit)s",
            params,
        ).fetchall()
        return [(_chunk(r), float(r[6])) for r in rows]

    def document_chunks(self, document_id: int, limit: int) -> list[IndexedChunk]:
        rows = self._conn.execute(
            f"SELECT {_CHUNK_COLS} FROM chunks c JOIN documents d ON d.id = c.document_id"
            " WHERE c.document_id = %s AND c.ord >= 1 AND d.deleted_at IS NULL ORDER BY c.ord LIMIT %s",
            (document_id, limit),
        ).fetchall()
        return [_chunk(r) for r in rows]

    def document_cards(self, document_ids: Sequence[int]) -> dict[int, DocumentCard]:
        if not document_ids:
            return {}
        rows = self._conn.execute(
            "SELECT d.id, d.kind, d.title, d.original_name, d.mime, d.size_bytes, d.status, d.status_detail,"
            " d.summary, d.keywords, d.partial_summary, cat.id, cat.name, cat.color_index,"
            " d.uploaded_by, a.login_id, d.created_at, d.updated_at, d.deleted_at"
            " FROM documents d"
            f" LEFT JOIN categories cat ON cat.id = coalesce(d.category_id, {UNCATEGORIZED_ID_SQL})"
            " LEFT JOIN accounts a ON a.id = d.uploaded_by"
            " WHERE d.id = ANY(%s)",
            (list(document_ids),),
        ).fetchall()
        out: dict[int, DocumentCard] = {}
        for r in rows:
            category = CategoryRef(r[11], r[12], r[13]) if r[11] is not None else None
            out[r[0]] = DocumentCard(
                id=r[0], kind=r[1], title=r[2], original_name=r[3], mime=r[4], size_bytes=r[5],
                status=r[6], status_detail=r[7], summary=r[8], keywords=tuple(r[9] or ()),
                partial_summary=r[10], category=category, uploaded_by_id=r[14], uploaded_by_login=r[15],
                created_at=r[16], updated_at=r[17], deleted_at=r[18],
            )
        return out
