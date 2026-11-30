"""PgSearchIndex: GIN 후보 고르기, 묶음 수 세기, pgvector 거리, 거르기, 자료 정보 (설계 §4.3, §8)."""
import pytest

from app.adapters.outbound.postgres.search_index import PgSearchIndex
from app.application.ports.search_index import SearchFilters
from app.application.search.search_documents import SearchDocuments
from app.domain.bigrams import query_bigrams
from tests.eval.seed import insert_category, insert_document, owner_id, uncategorized_id

NONE = SearchFilters()


class ConnUow:
    """시험용: 하나의 연결(끝나면 되돌림) 위에서 uow.search_index를 내준다."""

    def __init__(self, conn):
        self.search_index = PgSearchIndex(conn)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def idx(conn):
    return PgSearchIndex(conn)


def test_candidates_need_a_shared_bigram_and_skip_trash(conn, idx):
    a, _ = insert_document(conn, "브랜드 사례", "커피 회사의 브랜드 이야기")
    b, _ = insert_document(conn, "삭제됨", "브랜드 브랜드", deleted=True)
    c, _ = insert_document(conn, "여행", "제주 바다")
    got = idx.keyword_candidates({"브랜": 1.0}, NONE, 50)
    # 같은 시험용 데이터베이스에 다른 테스트가 남긴 자료가 있을 수 있어 이 테스트의 자료만 본다
    assert {d.document_id for d in got} & {a, b, c} == {a}


def test_candidates_are_ordered_by_matched_weight(conn, idx):
    a, _ = insert_document(conn, "가", "드문말 흔한말")
    b, _ = insert_document(conn, "나", "흔한말")
    got = idx.keyword_candidates({"드문": 5.0, "흔한": 1.0}, NONE, 50)
    assert got[0].document_id == a and got[0].ord in (0, 1)
    assert b in {c.document_id for c in got}


def test_candidate_limit(conn, idx):
    for i in range(5):
        insert_document(conn, f"문서{i}", "공통 단어")
    assert len(idx.keyword_candidates({"공통": 1.0}, NONE, 3)) == 3


def test_document_frequencies_and_total(conn, idx):
    base = idx.total_chunks()
    insert_document(conn, "하나", "사과 바나나")
    insert_document(conn, "둘", "사과")
    df = idx.document_frequencies(["사과", "없는"])
    assert df["사과"] >= 2 and df["없는"] == 0
    assert idx.total_chunks() == base + 4  # 메타 2 + 본문 2


def test_filters_by_category_kind_and_uncategorized(conn, idx):
    cat = insert_category(conn, "음식")
    a, _ = insert_document(conn, "김치", "김치 담그기", category_id=cat)
    b, _ = insert_document(conn, "김치 기사", "김치 수출", kind="url")
    g = {"김치": 1.0}
    assert {c.document_id for c in idx.keyword_candidates(g, SearchFilters(category_id=cat), 50)} == {a}
    assert {c.document_id for c in idx.keyword_candidates(g, SearchFilters(kind="url"), 50)} == {b}
    unc = SearchFilters(category_id=uncategorized_id(conn))
    assert b in {c.document_id for c in idx.keyword_candidates(g, unc, 50)}


def test_nearest_uses_model_dimension_and_trash(conn, idx):
    a, _ = insert_document(conn, "가까움", "본문 가", vectors={1: [1.0, 0.0, 0.0]})
    b, _ = insert_document(conn, "멀다", "본문 나", vectors={1: [0.0, 1.0, 0.0]})
    insert_document(conn, "휴지통", "본문 다", vectors={1: [1.0, 0.0, 0.0]}, deleted=True)
    insert_document(conn, "다른모델", "본문 라", vectors={1: [1.0, 0.0, 0.0]}, model="other")
    insert_document(conn, "다른길이", "본문 마", vectors={1: [1.0, 0.0, 0.0, 0.0]})
    got = idx.nearest_chunks([0.9, 0.1, 0.0], "test-model", NONE, 10)
    docs = [c.document_id for c, _ in got]
    assert docs[:2] == [a, b]
    assert len(docs) == 2
    assert got[0][1] > 0.9 and got[1][1] < 0.2


def test_nearest_without_model_name_picks_most_common_model(conn, idx):
    insert_document(conn, "x", "본문", vectors={1: [1.0, 0.0]}, model="m2")
    insert_document(conn, "y", "본문", vectors={1: [1.0, 0.0]}, model="m2")
    insert_document(conn, "z", "본문", vectors={1: [1.0, 0.0]}, model="m1")
    got = idx.nearest_chunks([1.0, 0.0], None, NONE, 10)
    assert len(got) == 2


def test_nearest_with_no_embeddings_is_empty(conn, idx):
    assert idx.nearest_chunks([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0], None, NONE, 10) == []


def test_document_rows_have_category_path_and_uploader(conn, idx):
    owner = owner_id(conn)
    cat = conn.execute(
        "INSERT INTO categories (name, color_index) VALUES ('브랜드', 2) RETURNING id"
    ).fetchone()[0]
    a, _ = insert_document(conn, "제목", "본문", category_id=cat, uploaded_by=owner, summary="요약", keywords=["k"])
    b, _ = insert_document(conn, "미분류 자료", "본문")
    rows = idx.document_rows([a, b])
    assert rows[a]["category"] == {"id": cat, "name": "브랜드", "color_index": 2,
                                   "path": [{"id": cat, "name": "브랜드"}]}
    assert rows[a]["uploader"]["login_id"] is not None and list(rows[a]["keywords"]) == ["k"]
    assert rows[b]["category"]["id"] == uncategorized_id(conn)


def test_document_chunks_are_body_chunks_in_order_and_skip_trash(conn, idx):
    a, ids = insert_document(conn, "긴 글", "첫 문단\n\n" + "가" * 400 + "\n\n" + "나" * 400)
    got = idx.document_chunks(a, 2)
    assert [c.ord for c in got] == [1, 2] and got[0].chunk_id == ids[1]
    b, _ = insert_document(conn, "지운 글", "본문", deleted=True)
    assert idx.document_chunks(b, 2) == []


def test_search_use_case_end_to_end_on_postgres(conn):
    insert_document(conn, "브랜드 리뉴얼 사례", "# 사례\n\n커피 회사가 브랜드를 새로 바꾼 이야기")
    insert_document(conn, "법률 상식", "계약할 때는 법 조항을 읽는다")
    insert_document(conn, "방법론", "연구 방법과 문법")
    svc = SearchDocuments(lambda: ConnUow(conn), lambda: None)
    out = svc.search("브랜드의")
    assert out.semantic_available is False
    assert out.results[0].document["title"] == "브랜드 리뉴얼 사례"
    law = svc.search("법")
    assert law.results[0].document["title"] == "법률 상식"
    assert "방법론" not in [r.document["title"] for r in law.results]


def test_query_bigrams_round_trip_through_text_array(conn, idx):
    insert_document(conn, "AI 노트", "AI 도구")
    grams = query_bigrams("ai")
    assert idx.document_frequencies(grams)["ai"] >= 1
