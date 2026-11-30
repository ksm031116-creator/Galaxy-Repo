import math

from app.domain.bigrams import (
    keyword_score,
    normalize_text,
    query_bigrams,
    text_bigrams,
    tokenize,
)

B = "␣"  # ␣


def test_normalize_unifies_width_case_and_removes_punctuation():
    assert normalize_text("ＡＢＣ  Hello, World!") == "abc hello world"


def test_normalize_empty_and_punctuation_only():
    assert normalize_text("") == ""
    assert normalize_text("...!?,") == ""


def test_tokenize_splits_on_whitespace_and_punctuation():
    assert tokenize("브랜드는, AI(인공지능)") == ["브랜드는", "ai", "인공지능"]


def test_text_bigrams_with_boundary_markers():
    assert text_bigrams("브랜드는") == [f"{B}브", "브랜", "랜드", "드는", f"는{B}"]


def test_particle_variants_share_stem_bigrams():
    stored = set(text_bigrams("브랜드는"))
    query = query_bigrams("브랜드의")
    assert query == [f"{B}브", "브랜", "랜드", "드의", f"의{B}"]
    assert {f"{B}브", "브랜", "랜드"} <= stored
    assert len(stored & set(query)) == 3


def test_two_char_word_is_handled_normally():
    assert query_bigrams("AI") == [f"{B}a", "ai", f"i{B}"]
    assert text_bigrams("AI") == [f"{B}a", "ai", f"i{B}"]


def test_one_char_query_means_word_start_only():
    assert query_bigrams("법") == [f"{B}법"]
    stored_hit = set(text_bigrams("법 개정"))
    stored_miss = set(text_bigrams("방법 문법"))
    assert f"{B}법" in stored_hit
    assert f"{B}법" not in stored_miss


def test_one_char_word_in_stored_text_has_start_and_end():
    assert text_bigrams("법") == [f"{B}법", f"법{B}"]


def test_mixed_korean_english_and_dedup():
    grams = text_bigrams("AI 브랜드 AI")
    assert len(grams) == len(set(grams))
    assert f"{B}a" in grams and f"{B}브" in grams


def test_empty_input():
    assert text_bigrams("") == []
    assert query_bigrams("   ") == []
    assert query_bigrams("!!!") == []


def test_very_long_input_is_linear_and_unique():
    text = "브랜드 사례 연구 " * 20000
    grams = text_bigrams(text)
    assert len(grams) == len(set(grams))
    assert "랜드" in grams


def test_deterministic_order():
    assert text_bigrams("가나다 라마") == text_bigrams("가나다 라마")


# ---- score ----


def _chunk(text: str):
    return text, text_bigrams(text)


def test_score_zero_for_empty_query_or_no_overlap():
    text, grams = _chunk("전혀 다른 내용")
    assert keyword_score("", text, grams, {}, 10) == 0.0
    assert keyword_score("zzzz", text, grams, {}, 10) == 0.0


def test_score_full_match_is_at_least_one():
    text, grams = _chunk("브랜드")
    assert keyword_score("브랜드", text, grams, {}, 10) >= 1.0


def test_score_without_whole_word_bonus_stays_in_unit_range():
    text, grams = _chunk("브랜드는 좋다")
    s = keyword_score("브랜드의", text, grams, {}, 10)
    assert 0.0 < s < 1.0


def test_rare_bigrams_outweigh_common_ones():
    n = 100
    df = {g: 90 for g in text_bigrams("저장")}
    df.update({g: 2 for g in text_bigrams("브랜드")})
    query = "브랜드 저장"
    rare_text, rare_grams = _chunk("브랜드")
    common_text, common_grams = _chunk("저장")
    s_rare = keyword_score(query, rare_text, rare_grams, df, n)
    s_common = keyword_score(query, common_text, common_grams, df, n)
    assert s_rare > s_common


def test_whole_word_bonus():
    q = "브랜드"
    t1, g1 = _chunk("브랜드 사례")
    t2, g2 = _chunk("브랜드는 사례")
    assert keyword_score(q, t1, g1, {}, 10) > keyword_score(q, t2, g2, {}, 10)


def test_one_char_query_does_not_match_inside_words():
    t_in, g_in = _chunk("방법 문법")
    t_hit, g_hit = _chunk("법 개정안")
    assert keyword_score("법", t_in, g_in, {}, 10) == 0.0
    assert keyword_score("법", t_hit, g_hit, {}, 10) > 0.0


def test_score_is_finite_when_df_exceeds_total():
    text, grams = _chunk("브랜드")
    df = {g: 999 for g in grams}
    assert math.isfinite(keyword_score("브랜드", text, grams, df, 5))


def test_combining_marks_stay_inside_words():
    assert tokenize("नमस्ते दुनिया") == ["नमस्ते", "दुनिया"]
    assert tokenize("สวัสดี") == ["สวัสดี"]
    assert normalize_text("café") == "café"


def test_korean_english_fullwidth_and_nfd_hangul_unchanged():
    import unicodedata

    assert tokenize("한글, Hello!") == ["한글", "hello"]
    assert tokenize("ＡＢＣ　１２３") == ["abc", "123"]
    nfd = unicodedata.normalize("NFD", "한글")
    assert tokenize(nfd) == ["한글"]
