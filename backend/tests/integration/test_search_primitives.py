"""검색의 바탕: 두 글자 묶음 겹침(GIN)과 pgvector 거리 (설계 §4.3, FR20)."""
import pytest


@pytest.fixture
def doc(conn):
    return conn.execute(
        "INSERT INTO documents (kind, content_hash, title) VALUES ('memo', 'h-search', 't') RETURNING id"
    ).fetchone()[0]


def _chunk(conn, doc, ord_, text, bigrams, vec):
    cid = conn.execute(
        "INSERT INTO chunks (document_id, ord, text, bigrams) VALUES (%s,%s,%s,%s) RETURNING id",
        (doc, ord_, text, bigrams),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO chunk_embeddings (chunk_id, model, dim, embedding) VALUES (%s,'m',3,%s::vector)",
        (cid, vec),
    )
    return cid


def test_bigram_overlap_picks_candidates_and_counts_document_frequency(conn, doc):
    a = _chunk(conn, doc, 1, "서울 날씨", ["서울", "울 ", " 날", "날씨"], "[1,0,0]")
    _chunk(conn, doc, 2, "부산 맛집", ["부산", "산 ", " 맛", "맛집"], "[0,1,0]")
    ids = [r[0] for r in conn.execute("SELECT id FROM chunks WHERE bigrams && %s", (["날씨", "없음"],))]
    assert ids == [a]
    df = conn.execute("SELECT count(*) FROM chunks WHERE bigrams @> ARRAY['서울']").fetchone()[0]
    assert df == 1


def test_vector_distance_orders_nearest_first_and_filters_by_model(conn, doc):
    near = _chunk(conn, doc, 1, "a", ["aa"], "[1,0,0]")
    far = _chunk(conn, doc, 2, "b", ["bb"], "[0,1,0]")
    rows = conn.execute(
        "SELECT chunk_id, embedding <=> '[0.9,0.1,0]'::vector AS d FROM chunk_embeddings WHERE model='m' ORDER BY d"
    ).fetchall()
    assert [r[0] for r in rows] == [near, far]
    assert rows[0][1] < rows[1][1]
    assert conn.execute("SELECT count(*) FROM chunk_embeddings WHERE model='other'").fetchone()[0] == 0
