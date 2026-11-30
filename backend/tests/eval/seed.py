"""시험용 자료를 SQL로 바로 넣는다. 조각내기·두 글자 묶음은 서비스와 같은 domain 코드를 쓴다.

다른 작업(ingest)의 저장소에 기대지 않기 위해 표에 직접 넣는다.
"""
import uuid

from app.domain.bigrams import text_bigrams
from app.domain.chunking import build_meta_chunk, chunk_markdown


def vector_literal(values):
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


def insert_document(
    conn,
    title,
    body="",
    *,
    kind="memo",
    original_name=None,
    summary=None,
    keywords=(),
    category_id=None,
    status="done",
    deleted=False,
    uploaded_by=None,
    ai_title=True,
    vectors=None,
    model="test-model",
    embedder=None,
):
    """자료 한 건과 그 조각(메타 0 + 본문 1..)을 넣고 (색인 글은 서비스와 같은 Chunk.index_text) (자료 번호, {ord: 조각 번호})를 돌려준다.

    ai_title=False면 title 칸을 비워 둔다(정리 전 자료). vectors: {ord: 숫자 목록}.
    embedder를 주면 서비스 색인과 같이 모든 조각의 index_text로 숫자를 만들어 넣는다(vectors 대신).
    """
    original_name = original_name or f"{title}.md"
    doc_id = conn.execute(
        "INSERT INTO documents (kind, original_name, content_hash, mime, size_bytes, title, summary, keywords,"
        " category_id, status, uploaded_by, deleted_at)"
        " VALUES (%s,%s,%s,'text/markdown',%s,%s,%s,%s,%s,%s,%s, CASE WHEN %s THEN now() END) RETURNING id",
        (kind, original_name, uuid.uuid4().hex, len(body.encode()), title if ai_title else None, summary,
         list(keywords), category_id if category_id is not None else uncategorized_id(conn), status, uploaded_by,
         deleted),
    ).fetchone()[0]
    if body:
        conn.execute(
            "INSERT INTO document_texts (document_id, markdown, converter) VALUES (%s,%s,'test')", (doc_id, body)
        )
    pieces = [build_meta_chunk(original_name, title if ai_title else None, summary, list(keywords))]
    pieces += chunk_markdown(body)
    ids = {}
    for p in pieces:
        ids[p.ord] = conn.execute(
            "INSERT INTO chunks (document_id, ord, heading_path, text, bigrams) VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (doc_id, p.ord, p.heading_path, p.text, text_bigrams(p.index_text)),
        ).fetchone()[0]
    if embedder is not None:
        model = embedder.model_name
        vectors = dict(zip([p.ord for p in pieces], embedder.embed_passages([p.index_text for p in pieces])))
    for ord_, vec in (vectors or {}).items():
        conn.execute(
            "INSERT INTO chunk_embeddings (chunk_id, model, dim, embedding) VALUES (%s,%s,%s,%s::vector)",
            (ids[ord_], model, len(vec), vector_literal(vec)),
        )
    return doc_id, ids


def insert_category(conn, name, description=None, slot_index=None, color_index=None, center=None):
    cx, cy, cz = center or (None, None, None)
    return conn.execute(
        "INSERT INTO categories (name, description, depth, slot_index, color_index, center_x, center_y, center_z)"
        " VALUES (%s,%s,1,%s,%s,%s,%s,%s) RETURNING id",
        (name, description, slot_index, color_index, cx, cy, cz),
    ).fetchone()[0]


def uncategorized_id(conn):
    return conn.execute(
        "SELECT id FROM categories WHERE created_by_kind='system' AND parent_id IS NULL ORDER BY id LIMIT 1"
    ).fetchone()[0]


def owner_id(conn, login="owner"):
    row = conn.execute("SELECT id FROM accounts WHERE role='owner'").fetchone()
    if row:
        return row[0]
    return conn.execute(
        "INSERT INTO accounts (login_id, role, status) VALUES (%s,'owner','setup_pending') RETURNING id", (login,)
    ).fetchone()[0]
