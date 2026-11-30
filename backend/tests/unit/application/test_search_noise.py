"""뜻 검색 잡음을 줄이는 일반 규칙(값과 이유: tests/eval/RESULTS.md). 가짜 숫자로 확인한다.

규칙: (1) 두 글자 이하 검색어는 뜻 검색을 쓰지 않는다. (2) 글이 너무 짧은 조각은 뜻 검색 후보가 아니다.
(3) 키워드로 걸리지 않은 자료는 뜻만으로 들어오려면 더 높은 기준값을 넘고 뜻 1등과의 차이가 작아야 한다.
"""
import pytest

from app.application.search.search_documents import SearchDocuments
from tests.unit.application.search_fakes import FakeDoc, FakeEmbedder, FakeUow, MemorySearchIndex

LONG = "이 글은 충분히 길어서 뜻 검색 후보가 될 수 있는 본문이다. "


def make(docs, embedder):
    uow = FakeUow(search_index=MemorySearchIndex(docs))
    return SearchDocuments(lambda: uow, lambda: embedder)


def ids(outcome):
    return [r.document["id"] for r in outcome.results]


def spread_docs():
    """본문 조각 하나씩. 검색어 숫자 [1, 0, 0] 과의 유사도를 정해 둔다."""
    return [
        FakeDoc(1, "고양이 사료 기록", LONG + "첫째.", vectors={1: [1.0, 0.0, 0.0]}),  # 1.00
        FakeDoc(2, "화분 물 주기 기록", LONG + "둘째.", vectors={1: [0.6, 0.8, 0.0]}),  # 0.60: 기준값 위, 1등과 차이 0.40
        FakeDoc(3, "세금 신고 기록", LONG + "셋째.", vectors={1: [0.45, 0.893, 0.0]}),  # 0.45: 뜻만 기준값(0.50) 아래
        FakeDoc(4, "여행 계획 기록", LONG + "넷째.", vectors={1: [0.97, 0.243, 0.0]}),  # 0.97: 1등 근처
    ]


def test_an_unrelated_query_returns_nothing():
    emb = FakeEmbedder({"zzqx unrelated query": [0.0, 0.0, 1.0]})  # 어떤 자료와도 수직(유사도 0)
    out = make(spread_docs(), emb).search("zzqx unrelated query")
    assert out.semantic_available is True and ids(out) == []


def test_semantic_only_hits_must_be_close_to_the_best_one():
    emb = FakeEmbedder({"zzqx similar query": [1.0, 0.0, 0.0]})
    found = ids(make(spread_docs(), emb).search("zzqx similar query"))
    assert set(found) == {1, 4}  # 1.00 과 0.97 만. 0.60 은 기준값 위여도 1등과 차이가 커서 뺀다


def test_semantic_only_hits_need_a_higher_floor_than_the_base_floor():
    # 0.45 는 기본 기준값(0.40)은 넘지만 키워드로 걸리지 않았으니 뜻만으로 들어오는 기준값(0.50) 아래다
    only_weak = [spread_docs()[2]]  # 이 자료만 있으면 0.45 가 곧 1등이라 "1등과의 차이" 규칙은 상관없다
    emb = FakeEmbedder({"zzqx other query": [1.0, 0.0, 0.0]})
    assert ids(make(only_weak, emb).search("zzqx other query")) == []
    strong = FakeEmbedder({"zzqx other query": [0.5, 0.866, 0.0]})  # 같은 자료와 유사도가 거의 1.0 이면 들어온다
    assert ids(make(only_weak, strong).search("zzqx other query")) == [3]


def test_a_document_found_by_keyword_keeps_its_other_chunks_above_the_base_floor():
    docs = [
        FakeDoc(1, "메모", LONG + "고양이 이야기", vectors={1: [0.45, 0.893, 0.0]}),  # 키워드로 걸리고, 유사도는 0.45
        FakeDoc(2, "다른 메모", LONG + "다른 이야기", vectors={1: [1.0, 0.0, 0.0]}),  # 뜻 1등
    ]
    out = make(docs, FakeEmbedder({"고양이": [1.0, 0.0, 0.0]})).search("고양이")
    assert 1 in ids(out)


def test_chunks_with_almost_no_text_are_not_semantic_candidates():
    # 파일 이름만 있는 조각과 제목만 있는 빈 조각은 어떤 검색어와도 유사도가 높게 나오는 "허브"다
    docs = [
        FakeDoc(1, "짧은", "", vectors={0: [1.0, 0.0, 0.0]}),
        FakeDoc(2, "본문 있는 자료", LONG, vectors={1: [0.8, 0.6, 0.0]}),
    ]
    found = ids(make(docs, FakeEmbedder({"zzqx any query": [1.0, 0.0, 0.0]})).search("zzqx any query"))
    assert 1 not in found and found == [2]


@pytest.mark.parametrize("query", ["법", "차", "AI", "앱"])
def test_queries_of_one_or_two_characters_use_no_semantic_expansion(query):
    emb = FakeEmbedder({query: [1.0, 0.0, 0.0]})
    out = make(spread_docs(), emb).search(query)
    assert ids(out) == []  # 이 자료들에는 그 글자가 없다. 뜻이 가까워 보여도 넣지 않는다


def test_three_character_queries_still_use_semantic_search():
    emb = FakeEmbedder({"zzqx": [1.0, 0.0, 0.0]})
    assert set(ids(make(spread_docs(), emb).search("zzqx"))) == {1, 4}
