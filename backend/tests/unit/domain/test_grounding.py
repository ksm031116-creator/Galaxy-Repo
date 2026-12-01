"""답이 근거 글 밖의 말을 덧붙였는지 재는 값싼 검사. 맞는 한국어 답은 통과해야 한다."""
import pytest

from app.domain.grounding import is_grounded, ungrounded_ratio

PASSAGE = "네 가지 조건이 모두 성립하면 교착 상태가 생긴다. 은행원 알고리즘으로 피할 수 있다."
QUESTION = "교착 상태는 어떻게 피할 수 있어?"
SOURCES = [PASSAGE, QUESTION]

ADDED_FACTS = [
    "교착 상태는 은행원 알고리즘으로 피할 수 있습니다. 교착 상태는 상호 배제, 점유와 대기, 비선점, 환형 대기의 "
    "네 가지 조건이 모두 성립할 때 생기므로 이 중 하나를 막으면 됩니다.",
    "은행원 알고리즘으로 피할 수 있습니다. 네 가지 조건은 상호 배제, 점유와 대기, 비선점, 환형 대기입니다.",
]
CORRECT = [
    "은행원 알고리즘으로 피할 수 있습니다.",
    "문서에는 네 가지 조건이 모두 성립하면 교착 상태가 생기며, 은행원 알고리즘으로 피할 수 있다고 나와 있습니다.",
    "교착 상태는 은행원 알고리즘을 사용하면 피할 수 있다고 합니다. 문서에는 그 이상의 설명이 없습니다.",
    "문서에 따르면 은행원 알고리즘으로 교착 상태를 피할 수 있습니다. 다만 구체적인 방법은 문서에 나와 있지 않습니다.",
    PASSAGE,
]


@pytest.mark.parametrize("answer", ADDED_FACTS)
def test_answer_that_adds_names_from_general_knowledge_is_not_grounded(answer):
    assert not is_grounded(answer, SOURCES)


@pytest.mark.parametrize("answer", CORRECT)
def test_correct_korean_answers_in_polite_or_plain_style_pass(answer):
    assert is_grounded(answer, SOURCES)


def test_correct_answer_that_paraphrases_two_cited_sentences_passes():
    sources = ["성능 점검 기록부와 사고 이력을 꼭 본다. 시운전으로 소음을 확인한다.", "중고차 살 때 봐야 하는 서류"]
    answer = "중고차를 살 때는 성능 점검 기록부와 사고 이력을 확인하고, 시운전으로 소음도 확인해야 합니다."
    assert is_grounded(answer, sources)
    extra = answer + " 또한 보험 이력 조회와 주행거리 조작 여부, 침수 여부를 확인하세요."
    assert not is_grounded(extra, sources)


def test_invented_number_counts_against_the_answer():
    sources = ["보증 기간은 구매일부터 시작한다."]
    assert ungrounded_ratio("보증 기간은 구매일부터 시작하며 2년 동안 유지됩니다.", sources) > ungrounded_ratio(
        "보증 기간은 구매일부터 시작합니다.", sources)


def test_empty_answer_has_nothing_to_add():
    assert ungrounded_ratio("", SOURCES) == 0.0 and is_grounded("", SOURCES)


def test_very_short_answer_is_never_rejected_by_chance():
    assert is_grounded("은행원 방식입니다", [PASSAGE])
