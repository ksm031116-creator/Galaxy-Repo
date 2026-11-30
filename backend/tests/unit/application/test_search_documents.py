"""문장 검색 일의 순서 (FR20, FR21, 설계 §5.2, §8)."""
import pytest

from app.application.ports.search_index import SearchFilters
from app.application.search.search_documents import SearchDocuments
from tests.unit.application.search_fakes import FakeDoc, FakeEmbedder, FakeUow, MemorySearchIndex

DOCS = [
    FakeDoc(1, "브랜드 리뉴얼 사례", "# 사례\n\n유명 커피 회사가 브랜드를 바꾼 이야기다.", category_id=3, summary="브랜드 이야기"),
    FakeDoc(2, "제주 여행 기록", "# 일정\n\n제주에서 사흘 동안 바다를 보았다.", kind="url", category_id=4),
    FakeDoc(3, "법률 상식", "계약서를 쓸 때 법 조항을 확인한다.", category_id=5),
    FakeDoc(4, "삭제된 브랜드 메모", "브랜드 브랜드 브랜드", deleted=True),
    FakeDoc(5, "AI 활용법", "생성형 AI로 문서를 요약한다.", category_id=5, vectors={1: [1.0, 0.0, 0.0]}),
    FakeDoc(6, "방법론 정리", "연구 방법과 문법을 정리했다.", category_id=5),
]


def make(docs=DOCS, embedder=None, **kw):
    idx = MemorySearchIndex(docs)
    uow = FakeUow(search_index=idx)
    return SearchDocuments(lambda: uow, lambda: embedder, **kw), uow


def ids(outcome):
    return [r.document["id"] for r in outcome.results]


def test_particles_still_find_the_document():
    svc, _ = make()
    assert ids(svc.search("브랜드의"))[0] == 1
    assert ids(svc.search("브랜드는"))[0] == 1


def test_trashed_documents_are_excluded():
    svc, _ = make()
    assert 4 not in ids(svc.search("브랜드"))


def test_single_character_query_matches_word_starts_only():
    svc, _ = make()
    found = ids(svc.search("법"))
    assert found[0] == 3
    assert 6 not in found  # "방법", "문법"은 "법"으로 시작하지 않는다


def test_two_letter_latin_query():
    svc, _ = make()
    assert ids(svc.search("AI"))[0] == 5


def test_category_and_kind_filters():
    svc, _ = make()
    assert ids(svc.search("브랜드", filters=SearchFilters(category_id=4))) == []
    assert ids(svc.search("제주", filters=SearchFilters(kind="url"))) == [2]
    assert ids(svc.search("제주", filters=SearchFilters(kind="file"))) == []


def test_meta_match_shows_summary_as_excerpt():
    svc, _ = make()
    hit = svc.search("리뉴얼").results[0]
    assert hit.document["id"] == 1 and hit.excerpt_from == "meta" and hit.excerpt == "브랜드 이야기"
    assert hit.heading_path is None


def test_body_match_shows_chunk_and_heading_path():
    svc, _ = make()
    hit = svc.search("사흘 동안 바다").results[0]
    assert hit.document["id"] == 2 and hit.excerpt_from == "body"
    assert "바다" in hit.excerpt and hit.heading_path == "일정"


def test_meta_without_summary_falls_back_to_meta_text():
    svc, _ = make()
    hit = svc.search("방법론").results[0]
    assert hit.excerpt_from == "meta" and "방법론" in hit.excerpt


def test_no_embedder_means_keyword_only():
    svc, _ = make(embedder=None)
    out = svc.search("브랜드")
    assert out.semantic_available is False and ids(out)[0] == 1


def test_embedder_failure_means_keyword_only_and_no_crash():
    svc, _ = make(embedder=FakeEmbedder(fail=True))
    out = svc.search("브랜드")
    assert out.semantic_available is False and ids(out)[0] == 1


def test_semantic_hit_is_added_when_similar_enough():
    emb = FakeEmbedder({"글 줄이기 도구": [0.9, 0.1, 0.0]})
    svc, _ = make(embedder=emb)
    out = svc.search("글 줄이기 도구")
    assert out.semantic_available is True
    assert 5 in ids(out)


def test_semantic_hits_below_threshold_are_dropped():
    emb = FakeEmbedder({"전혀 다른 말": [0.0, 1.0, 0.0]})
    svc, _ = make(embedder=emb, min_similarity=0.4)
    out = svc.search("전혀 다른 말")
    assert out.semantic_available is True and ids(out) == []


def test_semantic_only_looks_at_current_model():
    emb = FakeEmbedder({"글 줄이기 도구": [1.0, 0.0, 0.0]}, model_name="other-model")
    svc, _ = make(embedder=emb)
    assert 5 not in ids(svc.search("글 줄이기 도구"))


def test_blank_query_returns_nothing_without_touching_index():
    svc, uow = make()
    out = svc.search("   ")
    assert out.results == [] and uow.commits == 0


def test_limit_is_respected_and_scores_are_between_0_and_1():
    svc, _ = make()
    out = svc.search("브랜드 제주 법 AI 방법론", limit=2)
    assert len(out.results) == 2
    assert all(0.0 < r.score <= 1.0 for r in out.results)
    assert out.results[0].score >= out.results[1].score


def test_rare_bigrams_outrank_common_ones():
    docs = [FakeDoc(i, f"일반 메모 {i}", "저장해 둔 메모를 찾아줘") for i in range(1, 9)]
    docs.append(FakeDoc(20, "카페 메모", "저장해 둔 브랜드 사례"))
    svc, _ = make(docs)
    assert ids(svc.search("지난번 저장한 브랜드 사례 찾아줘"))[0] == 20


def test_passages_for_answer_exclude_meta_chunks_and_are_capped():
    svc, _ = make()
    passages, semantic = svc.passages("브랜드 제주 계약서 문서", count=2)
    assert len(passages) == 2 and all(p.ord >= 1 for p in passages)
    assert semantic is False


def test_passages_replace_meta_hits_with_the_documents_first_body_chunks():
    svc, _ = make()
    passages, _ = svc.passages("리뉴얼", count=6)  # "리뉴얼"은 제목(메타 조각)에만 있다
    assert [(p.document_id, p.ord) for p in passages] == [(1, 1)]


def test_passages_empty_for_unknown_words():
    svc, _ = make()
    assert svc.passages("쀍쀍", count=6)[0] == []
