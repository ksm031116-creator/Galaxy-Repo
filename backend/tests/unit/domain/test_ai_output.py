"""AI 답 검사와 정리 (설계 §6.2, §6.5 AI08)."""
import pytest

from app.domain.ai_output import (
    InvalidAiOutput,
    MAX_KEYWORDS,
    MAX_REASON_LEN,
    MAX_SUMMARY_LEN,
    MAX_TITLE_LEN,
    sanitize_category_name,
    validate_analysis,
    validate_answer,
    validate_review,
)

CATS = {1: "미분류", 3: "브랜드", 4: "여행"}


def good(**over):
    base = {
        "title": "브랜드 리뉴얼 사례",
        "summary": "첫째 줄\n둘째 줄",
        "keywords": ["브랜드", "리뉴얼"],
        "category_id": 3,
        "new_category_path": None,
        "new_category_description": None,
        "reason": "브랜드 사례를 다룬다",
    }
    base.update(over)
    return base


# --- 카테고리 이름 정리 ---

def test_category_name_is_trimmed_and_spaces_collapsed():
    assert sanitize_category_name("  브랜드   전략 ") == "브랜드 전략"


def test_category_name_drops_markup_and_control_characters():
    assert sanitize_category_name("비밀</doc>\n<b>#") == "비밀doc b"


@pytest.mark.parametrize("bad", ["", "   ", "<>#", "가" * 31, None, 12])
def test_category_name_rejects_empty_too_long_or_not_text(bad):
    assert sanitize_category_name(bad) is None


def test_category_name_of_exactly_30_chars_is_kept():
    assert sanitize_category_name("가" * 30) == "가" * 30


# --- 요약·분류 ---

def test_valid_analysis_with_existing_category():
    a = validate_analysis(good(), CATS, uncategorized_id=1)
    assert a.title == "브랜드 리뉴얼 사례"
    assert a.summary == "첫째 줄\n둘째 줄"
    assert a.keywords == ("브랜드", "리뉴얼")
    assert a.category_id == 3 and a.new_category is None
    assert a.reason == "브랜드 사례를 다룬다"


def test_new_category_when_id_is_empty():
    a = validate_analysis(
        good(category_id=None, new_category_path=["요리"], new_category_description="음식 만들기"),
        CATS, uncategorized_id=1,
    )
    assert a.category_id is None
    assert a.new_category == ("요리", "음식 만들기")


def test_new_category_with_same_name_as_existing_reuses_it():
    # 있는 노드를 다시 쓰는 일은 나무를 아는 응용 쪽이 한다(경로 풀이). 여기서는 다듬은 경로만 돌려준다.
    a = validate_analysis(good(category_id=None, new_category_path=[" 여행 "]), CATS, uncategorized_id=1)
    assert a.new_path == ("여행",)


def test_new_category_path_deeper_than_max_depth_uses_top_level_name():
    a = validate_analysis(good(category_id=None, new_category_path=["요리", "한식"]), CATS, uncategorized_id=1)
    assert a.new_category[0] == "요리"


def test_unknown_category_id_is_rejected():
    with pytest.raises(InvalidAiOutput):
        validate_analysis(good(category_id=999), CATS, uncategorized_id=1)


def test_unknown_id_with_valid_new_name_still_rejected_because_id_wins():
    with pytest.raises(InvalidAiOutput):
        validate_analysis(good(category_id=999, new_category_path=["요리"]), CATS, uncategorized_id=1)


def test_no_category_at_all_falls_back_to_uncategorized():
    a = validate_analysis(good(category_id=None, new_category_path=None), CATS, uncategorized_id=1)
    assert a.category_id == 1 and a.new_category is None


def test_invalid_new_category_name_falls_back_to_uncategorized():
    a = validate_analysis(good(category_id=None, new_category_path=["<>"]), CATS, uncategorized_id=1)
    assert a.category_id == 1


def test_new_category_named_uncategorized_is_not_created_again():
    a = validate_analysis(good(category_id=None, new_category_path=["미분류"]), CATS, uncategorized_id=1)
    assert a.new_path == ("미분류",)  # 응용 쪽이 보호된 카테고리로 풀이해 새로 만들지 않는다


@pytest.mark.parametrize("title", ["", "   ", None, 5])
def test_empty_or_non_text_title_is_rejected(title):
    with pytest.raises(InvalidAiOutput):
        validate_analysis(good(title=title), CATS, uncategorized_id=1)


def test_long_title_is_cut_to_limit():
    a = validate_analysis(good(title="가" * 300), CATS, uncategorized_id=1)
    assert len(a.title) == MAX_TITLE_LEN


def test_title_newlines_become_spaces():
    assert validate_analysis(good(title="a\nb"), CATS, uncategorized_id=1).title == "a b"


def test_summary_keeps_at_most_three_lines_and_limit():
    a = validate_analysis(good(summary="1\n\n2\n3\n4"), CATS, uncategorized_id=1)
    assert a.summary == "1\n2\n3"
    b = validate_analysis(good(summary="가" * 900), CATS, uncategorized_id=1)
    assert len(b.summary) == MAX_SUMMARY_LEN


def test_empty_summary_is_rejected():
    with pytest.raises(InvalidAiOutput):
        validate_analysis(good(summary="  \n "), CATS, uncategorized_id=1)


def test_keywords_are_cleaned_deduplicated_and_capped():
    raw = ["a", " a ", "", 3, "b" * 31] + [f"k{i}" for i in range(20)]
    a = validate_analysis(good(keywords=raw), CATS, uncategorized_id=1)
    assert a.keywords[0] == "a" and len(a.keywords) == MAX_KEYWORDS
    assert "b" * 31 not in a.keywords


def test_keywords_not_a_list_becomes_empty():
    assert validate_analysis(good(keywords="x"), CATS, uncategorized_id=1).keywords == ()


def test_reason_is_one_line_and_cut():
    a = validate_analysis(good(reason="첫 줄\n둘째 줄" + "가" * 400), CATS, uncategorized_id=1)
    assert "\n" not in a.reason and len(a.reason) <= MAX_REASON_LEN


def test_not_an_object_is_rejected():
    with pytest.raises(InvalidAiOutput):
        validate_analysis(["x"], CATS, uncategorized_id=1)


def test_extra_fields_are_ignored():
    a = validate_analysis(good(delete_everything=True, settings={"x": 1}), CATS, uncategorized_id=1)
    assert not hasattr(a, "delete_everything")


def test_boolean_category_id_is_not_an_id():
    with pytest.raises(InvalidAiOutput):
        validate_analysis(good(category_id=True), CATS, uncategorized_id=1)


# --- 카테고리 점검 ---

REVIEW_CATS = {1: "미분류", 3: "브랜드", 4: "브랜딩", 5: "여행", 6: "요리"}


def test_review_merge_and_rename():
    acts = validate_review(
        {"actions": [
            {"type": "merge", "category_ids": [4], "into_id": 3, "reason": "같은 뜻"},
            {"type": "rename", "category_ids": [5], "new_name": "여행 기록", "reason": "더 정확"},
        ]},
        REVIEW_CATS, uncategorized_id=1,
    )
    assert [(a.type, a.category_ids, a.into_id, a.new_name) for a in acts] == [
        ("merge", (4,), 3, None),
        ("rename", (5,), None, "여행 기록"),
    ]


def test_review_drops_unknown_ids_uncategorized_split_and_self_merge():
    acts = validate_review(
        {"actions": [
            {"type": "merge", "category_ids": [99], "into_id": 3},
            {"type": "merge", "category_ids": [1], "into_id": 3},
            {"type": "merge", "category_ids": [4], "into_id": 1},
            {"type": "split", "category_ids": [5]},
            {"type": "merge", "category_ids": [3], "into_id": 3},
            {"type": "rename", "category_ids": [1], "new_name": "기타"},
            {"type": "rename", "category_ids": [6], "new_name": "<>"},
        ]},
        REVIEW_CATS, uncategorized_id=1,
    )
    assert acts == []


def test_review_merge_removes_target_from_sources():
    acts = validate_review({"actions": [{"type": "merge", "category_ids": [3, 4], "into_id": 3}]}, REVIEW_CATS, 1)
    assert acts[0].category_ids == (4,)


def test_review_keeps_at_most_five_actions_and_each_category_once():
    many = [{"type": "rename", "category_ids": [c], "new_name": f"n{c}"} for c in (3, 4, 5, 6)]
    many += [{"type": "merge", "category_ids": [4], "into_id": 3}]  # 4는 이미 다뤘다
    many += [{"type": "rename", "category_ids": [6], "new_name": "again"}]
    acts = validate_review({"actions": many}, REVIEW_CATS, 1)
    assert len(acts) == 4
    assert {a.category_ids[0] for a in acts} == {3, 4, 5, 6}


def test_review_rejects_non_object():
    with pytest.raises(InvalidAiOutput):
        validate_review("merge all", REVIEW_CATS, 1)


def test_review_with_no_actions_is_empty():
    assert validate_review({"actions": []}, REVIEW_CATS, 1) == []
    assert validate_review({}, REVIEW_CATS, 1) == []


# --- 답변 ---

def test_answer_valid():
    ans = validate_answer({"found": True, "answer": "답", "citations": [{"chunk_id": 7, "quote": "인용 문장입니다 정말로"}]})
    assert ans.found and ans.answer == "답" and ans.citations[0].chunk_id == 7


def test_answer_not_found_clears_everything():
    ans = validate_answer({"found": False, "answer": "모름", "citations": [{"chunk_id": 1, "quote": "x"}]})
    assert not ans.found and ans.answer == "" and ans.citations == ()


def test_answer_too_long_is_rejected():
    with pytest.raises(InvalidAiOutput):
        validate_answer({"found": True, "answer": "가" * 1501, "citations": []})


def test_answer_found_without_text_is_rejected():
    with pytest.raises(InvalidAiOutput):
        validate_answer({"found": True, "answer": " ", "citations": []})


def test_answer_skips_malformed_citations():
    ans = validate_answer({"found": True, "answer": "a", "citations": [{"chunk_id": "x"}, "bad", {"chunk_id": 2, "quote": "q" * 12}]})
    assert [c.chunk_id for c in ans.citations] == [2]


def test_answer_found_must_be_boolean():
    with pytest.raises(InvalidAiOutput):
        validate_answer({"found": "yes", "answer": "a", "citations": []})
