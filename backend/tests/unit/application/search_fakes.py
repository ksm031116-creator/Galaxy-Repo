"""검색 일의 순서를 위한 메모리 가짜. 점수는 진짜와 같은 domain 함수가 매긴다."""
import math
from dataclasses import dataclass, field

from app.application.ports.search_index import IndexedChunk, SearchFilters
from app.domain.bigrams import text_bigrams
from app.domain.chunking import build_meta_chunk, chunk_markdown


@dataclass
class FakeDoc:
    id: int
    title: str
    body: str = ""
    kind: str = "memo"
    category_id: int | None = None
    summary: str | None = None
    deleted: bool = False
    vectors: dict = field(default_factory=dict)  # ord -> vector


class MemorySearchIndex:
    def __init__(self, docs, model="fake-model"):
        self.docs = {d.id: d for d in docs}
        self.model = model
        self.chunks: list[IndexedChunk] = []
        self.vectors: dict[int, tuple[str, list[float]]] = {}
        cid = 0
        for d in docs:
            pieces = [build_meta_chunk(d.title + ".txt", d.title, d.summary, [])] + chunk_markdown(d.body)
            for p in pieces:
                cid += 1
                self.chunks.append(IndexedChunk(cid, d.id, p.ord, p.text, p.heading_path or None, tuple(text_bigrams(p.index_text))))
                if p.ord in d.vectors:
                    self.vectors[cid] = (model, d.vectors[p.ord])

    def _alive(self, c, f: SearchFilters):
        d = self.docs[c.document_id]
        if d.deleted:
            return False
        if f.category_id is not None and d.category_id != f.category_id:
            return False
        return f.kind is None or d.kind == f.kind

    def total_chunks(self):
        return len(self.chunks)

    def document_frequencies(self, bigrams):
        return {g: sum(1 for c in self.chunks if g in c.bigrams) for g in bigrams}

    def keyword_candidates(self, weights, filters, limit):
        scored = []
        for c in self.chunks:
            if not self._alive(c, filters):
                continue
            s = sum(w for g, w in weights.items() if g in c.bigrams)
            if s > 0:
                scored.append((s, c))
        scored.sort(key=lambda t: -t[0])
        return [c for _, c in scored[:limit]]

    def nearest_chunks(self, vector, model, filters, limit):
        out = []
        for c in self.chunks:
            if c.chunk_id not in self.vectors or not self._alive(c, filters):
                continue
            m, v = self.vectors[c.chunk_id]
            if model is not None and m != model:
                continue
            dot = sum(a * b for a, b in zip(v, vector))
            n = math.sqrt(sum(a * a for a in v)) * math.sqrt(sum(b * b for b in vector))
            out.append((c, dot / n if n else 0.0))
        out.sort(key=lambda t: -t[1])
        return out[:limit]

    def document_chunks(self, document_id, limit):
        if self.docs[document_id].deleted:
            return []
        return sorted((c for c in self.chunks if c.document_id == document_id and c.ord >= 1),
                      key=lambda c: c.ord)[:limit]

    def document_rows(self, ids):
        out = {}
        for i in ids:
            d = self.docs[i]
            category = ({"id": d.category_id, "name": f"c{d.category_id}", "color_index": 0,
                         "path": [{"id": d.category_id, "name": f"c{d.category_id}"}]} if d.category_id else None)
            out[i] = {
                "id": d.id, "kind": d.kind, "title": d.title, "original_name": d.title + ".txt", "mime": "text/plain",
                "size_bytes": 10, "status": "done", "status_detail": None, "summary": d.summary, "keywords": [],
                "partial_summary": False, "category": category, "uploader": {"id": 1, "login_id": "owner"},
                "created_at": None, "updated_at": None, "deleted_at": None,
            }
        return out


class FakeUow:
    """with uow: uow.<이름> 을 흉내 낸다. 저장소는 이름별로 넘긴다."""

    def __init__(self, **repos):
        self._repos = repos
        self.commits = 0
        self.rollbacks = 0
        self.depth = 0

    def __enter__(self):
        self.depth += 1
        return self

    def __exit__(self, exc_type, exc, tb):
        self.depth -= 1
        if exc_type is None:
            self.commits += 1
        else:
            self.rollbacks += 1
        return False

    def commit(self):
        pass

    def rollback(self):
        pass

    def __getattr__(self, name):
        repos = self.__dict__.get("_repos", {})
        if name in repos:
            return repos[name]
        raise AttributeError(name)


class FakeEmbedder:
    def __init__(self, table=None, fail=False, model_name="fake-model"):
        self.table = table or {}
        self.fail = fail
        self.model_name = model_name
        self.calls = []

    def embed_query(self, text):
        self.calls.append(text)
        if self.fail:
            raise RuntimeError("model broke")
        return self.table.get(text, [0.0, 0.0, 1.0])
