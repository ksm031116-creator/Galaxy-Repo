"""문장 검색 (FR20, FR21, 설계 §5.2, §8). Claude를 쓰지 않는다.

순서: 검색어 -> 두 글자 묶음 -> 묶음별 조각 수(idf) -> GIN 후보 -> keyword_score로 위 30개
-> (모델이 있으면) 뜻 검색 위 30개 중 기준값 이상 -> RRF 합치기 -> 자료별 묶기 -> 자료 정보.

결정 사항:
- 뜻 검색 기준값(코사인 유사도) 기본 0.40. S5에서 실제 모델로 다시 정한다.
- 뜻 검색 잡음을 줄이는 일반 규칙 셋(값과 이유는 tests/eval/RESULTS.md):
  1) 검색어가 두 글자 이하면 뜻 검색을 쓰지 않는다(뜻이 거의 없어 아무 글에나 가깝게 나온다).
  2) 글이 너무 짧은 조각(파일 이름만 있는 조각, 제목만 있는 빈 조각)은 뜻 검색 후보에서 뺀다. 이런 조각은 어떤
     검색어에도 높은 유사도가 나오는 "허브"다.
  3) 키워드로 걸리지 않은 자료는 뜻만으로 들어오려면 더 높은 기준값(0.50)을 넘고, 뜻 1등과의 차이가 0.12 이내여야 한다.
     키워드로 이미 걸린 자료의 다른 조각은 기본 기준값(0.40)만 넘으면 된다.
- 키워드 후보는 겹친 idf 합이 큰 순으로 500개까지 받아 domain 함수로 다시 점수를 매긴다.
  점수 매길 글은 색인 쪽과 같은 `Chunk.index_text`(제목 경로 + 본문)다.
- 점수는 RRF 점수를 "두 순위표 모두 1등"(2/61)으로 나눠 0~1로 만든다(넘으면 1).
- 키워드 조각은 점수가 1등 조각 점수의 35% 이상인 것만 쓴다. 흔한 묶음 하나("다␣")만 겹친
  조각이 여러 개 걸려 RRF의 "여러 조각 보너스"로 진짜 정답을 밀어내는 일을 막는다.
- 검색어 숫자 만들기가 실패하면 키워드 결과만 돌려주고 semantic_available=False.
- 자료 정보는 자료 목록과 같은 `summary_view`(DocumentSummary)로 만든다.
- 본문이 빈 조각(제목만 있는 구역)이 가장 잘 맞으면 발췌로 제목 경로를 보여 준다.
"""
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.application.documents.views import summary_view
from app.application.ports.search_index import IndexedChunk, QueryEmbedder, SearchFilters
from app.domain.bigrams import bigram_idf, keyword_score, query_bigrams
from app.domain.chunking import Chunk
from app.domain.ranking import RRF_K, ChunkRef, fuse_and_group, rrf_fuse

KEYWORD_TOP = 30
SEMANTIC_TOP = 30
CANDIDATE_LIMIT = 500
DEFAULT_MIN_SIMILARITY = 0.40
MIN_KEYWORD_RATIO = 0.35
SEMANTIC_ONLY_MIN_SIMILARITY = 0.50
SEMANTIC_MARGIN = 0.12
MIN_SEMANTIC_CHARS = 15
NO_SEMANTIC_MAX_QUERY_CHARS = 2
META_SUBSTITUTES = 2
MAX_QUERY_LEN = 500
_BEST_POSSIBLE = 2.0 / (RRF_K + 1)


@dataclass(frozen=True)
class SearchHit:
    document: dict  # DocumentSummary
    score: float
    excerpt: str
    excerpt_from: str  # body | meta
    heading_path: str | None


@dataclass(frozen=True)
class SearchOutcome:
    query: str
    semantic_available: bool
    results: list[SearchHit]


def index_text(c: IndexedChunk) -> str:
    """색인 쪽(ingest/indexing.py)과 같은 글: domain Chunk.index_text."""
    return Chunk(c.ord, c.heading_path or "", c.text).index_text


def _ref(c: IndexedChunk) -> ChunkRef:
    return ChunkRef(chunk_id=c.chunk_id, document_id=c.document_id, ord=c.ord, text=c.text)


class SearchDocuments:
    def __init__(
        self,
        uow_factory: Callable[[], object],
        embedder_provider: Callable[[], QueryEmbedder | None],
        min_similarity: float = DEFAULT_MIN_SIMILARITY,
        min_keyword_ratio: float = MIN_KEYWORD_RATIO,
        keyword_top: int = KEYWORD_TOP,
        semantic_top: int = SEMANTIC_TOP,
        candidate_limit: int = CANDIDATE_LIMIT,
        semantic_only_min: float = SEMANTIC_ONLY_MIN_SIMILARITY,
        semantic_margin: float = SEMANTIC_MARGIN,
        min_semantic_chars: int = MIN_SEMANTIC_CHARS,
        no_semantic_max_query_chars: int = NO_SEMANTIC_MAX_QUERY_CHARS,
    ) -> None:
        self._uow_factory = uow_factory
        self._embedder_provider = embedder_provider
        self._min_similarity = min_similarity
        self._min_keyword_ratio = min_keyword_ratio
        self._keyword_top = keyword_top
        self._semantic_top = semantic_top
        self._candidate_limit = candidate_limit
        self._semantic_only_min = semantic_only_min
        self._semantic_margin = semantic_margin
        self._min_semantic_chars = min_semantic_chars
        self._no_semantic_max_query_chars = no_semantic_max_query_chars

    def _embed(self, query: str) -> tuple[Sequence[float] | None, str | None]:
        embedder = self._embedder_provider()
        if embedder is None:
            return None, None
        try:
            vector = list(embedder.embed_query(query))
        except Exception:  # 모델 오류는 검색 전체를 멈추지 않는다(§5.2-4)
            return None, None
        if not vector:
            return None, None
        return vector, getattr(embedder, "model_name", None)

    def _rank(self, index, query: str, vector, model, filters: SearchFilters):
        grams = query_bigrams(query)
        keyword: list[IndexedChunk] = []
        if grams:
            df = index.document_frequencies(grams)
            total = index.total_chunks()
            weights = {g: bigram_idf(df.get(g, 0), total) for g in grams}
            candidates = index.keyword_candidates(weights, filters, self._candidate_limit)
            scored = [(c, keyword_score(query, index_text(c), c.bigrams, df, total)) for c in candidates]
            scored = [t for t in scored if t[1] > 0.0]
            scored.sort(key=lambda t: -t[1])  # 안정 정렬: 동점은 후보 순서
            if scored:
                floor = scored[0][1] * self._min_keyword_ratio
                scored = [t for t in scored if t[1] >= floor]
            keyword = [c for c, _ in scored[: self._keyword_top]]
        semantic: list[IndexedChunk] = []
        if vector is not None and len("".join(query.split())) > self._no_semantic_max_query_chars:
            near = index.nearest_chunks(vector, model, filters, self._semantic_top)
            near = [(c, sim) for c, sim in near if len(c.text.strip()) >= self._min_semantic_chars]
            best = max((sim for _, sim in near), default=0.0)
            keyword_docs = {c.document_id for c in keyword}
            for c, sim in near:
                if sim < self._min_similarity:
                    continue
                if c.document_id in keyword_docs or (sim >= self._semantic_only_min and sim >= best - self._semantic_margin):
                    semantic.append(c)
        return keyword, semantic

    def search(self, query: str, limit: int = 20, filters: SearchFilters | None = None) -> SearchOutcome:
        query = (query or "").strip()[:MAX_QUERY_LEN]
        filters = filters or SearchFilters()
        if not query_bigrams(query):
            return SearchOutcome(query, self._embedder_provider() is not None, [])
        vector, model = self._embed(query)
        with self._uow_factory() as uow:
            index = uow.search_index
            keyword, semantic = self._rank(index, query, vector, model, filters)
            by_id = {c.chunk_id: c for c in (*keyword, *semantic)}
            grouped = fuse_and_group([_ref(c) for c in keyword], [_ref(c) for c in semantic], limit=limit)
            rows = index.document_rows([g.document_id for g in grouped])
        hits: list[SearchHit] = []
        for g in grouped:
            row = rows.get(g.document_id)
            if row is None:
                continue
            chunk = by_id[g.best_chunk_id]
            if g.best_is_meta:
                excerpt, origin, heading = (row.get("summary") or chunk.text), "meta", None
            else:
                heading = chunk.heading_path or None
                excerpt, origin = (chunk.text or heading or ""), "body"
            score = round(min(1.0, g.score / _BEST_POSSIBLE), 4)
            hits.append(SearchHit(summary_view(row), score, excerpt, origin, heading))
        return SearchOutcome(query, vector is not None, hits)

    def passages(
        self, query: str, count: int = 6, filters: SearchFilters | None = None
    ) -> tuple[list[IndexedChunk], bool]:
        """AI 답변에 보낼 본문 조각(메타 조각과 글이 빈 조각 제외) 위 count개와 뜻 검색 사용 여부."""
        query = (query or "").strip()[:MAX_QUERY_LEN]
        if not query_bigrams(query):
            return [], False
        vector, model = self._embed(query)
        with self._uow_factory() as uow:
            index = uow.search_index
            keyword, semantic = self._rank(index, query, vector, model, filters or SearchFilters())
            by_id = {c.chunk_id: c for c in (*keyword, *semantic)}
            fused = rrf_fuse([[c.chunk_id for c in keyword], [c.chunk_id for c in semantic]])
            body: list[IndexedChunk] = []
            seen: set[int] = set()
            for cid, _ in fused:
                hit = by_id[cid]
                # 메타 조각(제목·파일 이름)이나 제목만 있는 조각으로 걸린 자료는 그 자료의 앞 본문 조각으로 대신한다
                if hit.ord >= 1 and hit.text.strip():
                    picks = [hit]
                else:
                    picks = index.document_chunks(hit.document_id, META_SUBSTITUTES + 2)
                for p in picks:
                    if p.chunk_id not in seen and p.text.strip() and len(body) < count:
                        seen.add(p.chunk_id)
                        body.append(p)
                if len(body) >= count:
                    break
        return body, vector is not None
