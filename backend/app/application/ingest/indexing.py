"""조각내기와 색인 (설계 §5.1-6, §8). 지우고 다시 넣으므로 두 번 돌아도 결과가 같다."""
import logging
from collections.abc import Callable

from app.application.ports.ingest import ChunkRecord, Embedder
from app.domain.bigrams import text_bigrams
from app.domain.chunking import Chunk, build_meta_chunk, chunk_markdown

log = logging.getLogger("ingest")

SCOPE_ALL = "all"
SCOPE_META = "meta"


def _meta_chunk(doc: dict) -> Chunk:
    name = doc.get("original_name") or doc.get("source_url") or ""
    analyzed = doc.get("summary") is not None or doc.get("title_locked")
    return build_meta_chunk(name, doc.get("title") if analyzed else None, doc.get("summary"), doc.get("keywords"))


def _mean(vectors: list[list[float]]) -> list[float] | None:
    if not vectors:
        return None
    n = len(vectors)
    return [sum(v[i] for v in vectors) / n for i in range(len(vectors[0]))]


class Indexer:
    def __init__(self, uow_factory: Callable, embedder: Embedder) -> None:
        self._uow = uow_factory
        self._embedder = embedder

    def index(self, document_id: int, scope: str = SCOPE_ALL) -> None:
        with self._uow() as uow:
            doc = uow.documents.get(document_id)
            if doc is None:
                return
            text_row = uow.document_texts.get(document_id) if scope == SCOPE_ALL else None
        meta = _meta_chunk(doc)
        body = chunk_markdown(text_row["markdown"]) if text_row and text_row["markdown"].strip() else []
        chunks = ([meta] if meta.text else [Chunk(0, "", doc.get("original_name") or "")]) + body
        # 두 글자 묶음과 뜻 검색 숫자는 제목 경로 + 본문(Chunk.index_text)으로 만든다. 검색 쪽도 같은 글로 점수를 매긴다.
        vectors = self._embed([c.index_text for c in chunks])  # 묶음 밖: 오래 걸릴 수 있다
        records = [
            ChunkRecord(c.ord, c.heading_path, c.text, text_bigrams(c.index_text), vectors[i] if vectors else None)
            for i, c in enumerate(chunks)
        ]
        with self._uow() as uow:
            if scope == SCOPE_META:
                uow.chunks.replace_meta(document_id, records[0], self._embedder.model_name)
            else:
                doc_vec = _mean([r.embedding for r in records[1:] if r.embedding]) if vectors else None
                uow.chunks.replace_all(document_id, records, self._embedder.model_name, doc_vec)

    def _embed(self, texts: list[str]) -> list[list[float]] | None:
        try:
            vectors = self._embedder.embed_passages(texts)
        except Exception:  # 모델을 못 쓰면 키워드 검색만 되게 둔다(설계 §5.2)
            log.exception("embedding failed; indexing keywords only")
            return None
        return vectors if len(vectors) == len(texts) else None
