from app.domain.citations import (
    Citation,
    filter_valid_citations,
    is_valid_quote,
    normalize_for_match,
)

CHUNK = "브랜드 리뉴얼은 2023년에 시작되었으며, 고객 인지도가 35% 올랐다. 이후 사례 연구가 이어졌다."


def test_normalize_removes_space_punct_and_unifies_width():
    assert normalize_for_match("Ａ B,c.  가 나！") == "ABc가나"


def test_exact_quote_passes():
    assert is_valid_quote("고객 인지도가 35% 올랐다", CHUNK)


def test_spacing_and_punctuation_changes_pass():
    assert is_valid_quote("고객인지도가35 올랐다", CHUNK)
    assert is_valid_quote("브랜드 리뉴얼은, 2023년에 시작되었으며", CHUNK)


def test_fullwidth_variant_passes():
    assert is_valid_quote("２０２３년에 시작되었으며", CHUNK)


def test_quote_not_in_chunk_fails():
    assert not is_valid_quote("전혀 없는 문장이 여기에 있습니다", CHUNK)


def test_quote_length_bounds():
    assert not is_valid_quote("브랜드 리뉴얼", CHUNK)
    long_chunk = "가" * 400
    assert is_valid_quote("가" * 300, long_chunk)
    assert not is_valid_quote("가" * 301, long_chunk)
    assert is_valid_quote("가" * 10, long_chunk)
    assert not is_valid_quote("가" * 9, long_chunk)


def test_empty_and_punctuation_only_quote_fail():
    assert not is_valid_quote("", CHUNK)
    assert not is_valid_quote("..........", "..........abc")


def test_filter_keeps_only_valid_and_sent_chunks():
    sent = {1: CHUNK, 2: "다른 조각의 내용은 이렇습니다. 중요한 숫자는 열두 개다."}
    cites = [
        Citation(1, "고객 인지도가 35% 올랐다"),
        Citation(1, "없는 문장입니다 정말로 없는"),
        Citation(3, "고객 인지도가 35% 올랐다"),
        Citation(2, "중요한 숫자는 열두 개다"),
    ]
    assert filter_valid_citations(cites, sent) == [cites[0], cites[3]]


def test_filter_all_fail_returns_empty():
    assert filter_valid_citations([Citation(1, "없는 문장입니다 정말로 없는")], {1: CHUNK}) == []
    assert filter_valid_citations([], {1: CHUNK}) == []


def test_min_length_is_measured_after_normalisation():
    assert not is_valid_quote("a, b, c, d, e", "xx abcde yy")
    assert not is_valid_quote(".,.,.,.,.,.,.,x", "x")
    assert not is_valid_quote("가 . . . . . . . . 나", "가나")


def test_max_length_still_measured_on_original():
    long_chunk = "가" * 400
    assert is_valid_quote("가" * 300, long_chunk)
    assert not is_valid_quote("가" * 300 + "  " + "가", long_chunk)
