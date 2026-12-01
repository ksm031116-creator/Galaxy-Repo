"""FR116 분류 뿌리: 경로 글 해석·검증, 뿌리 강제 규칙, 뿌리 밖으로 가는 동작 판정 (순수)."""
import pytest

from app.domain.category_root import (
    InvalidCategoryRoot,
    RootChoice,
    enforce_root,
    format_path,
    merge_stays_in_root,
    parse_category_root,
    parse_import_title,
    stays_in_roots,
    subtree_ids,
)

# 1 미분류, 2 학습, 3 학습>텍스트 처리, 4 학습>텍스트 처리>토큰화, 5 연구, 6 연구>논문
NODES = [(1, None), (2, None), (3, 2), (4, 3), (5, None), (6, 5)]
ROOT_PATH = ("학습", "텍스트 처리")


# --- 경로 글 해석 ---

def test_parse_splits_on_the_separator_and_trims_every_name():
    assert parse_category_root("학습 > 텍스트 처리", 4) == ("학습", "텍스트 처리")
    assert parse_category_root("  학습>  텍스트 처리  ", 4) == ("학습", "텍스트 처리")
    assert parse_category_root("연구", 4) == ("연구",)


def test_parse_cleans_names_like_category_names_are_cleaned():
    assert parse_category_root("학습 > C/C++ [기초]", 4) == ("학습", "CC++ 기초")


@pytest.mark.parametrize("bad", ["", "   ", "학습 > ", " > 학습", "학습 > > 처리", "가" * 31, "학습 > " + "나" * 31,
                                 "///", "a > b > c > d > e", None, 3, ["학습"]])
def test_parse_rejects_empty_levels_long_names_and_too_deep_paths(bad):
    with pytest.raises(InvalidCategoryRoot) as e:
        parse_category_root(bad, 4)
    assert e.value.field == "category_root"


def test_parse_depth_limit_follows_the_given_max_depth():
    assert parse_category_root("a > b > c > d", 4) == ("a", "b", "c", "d")
    with pytest.raises(InvalidCategoryRoot):
        parse_category_root("a > b", 1)
    assert parse_category_root("가" * 30, 1) == ("가" * 30,)


def test_format_path_joins_with_the_separator():
    assert format_path(("학습", "텍스트 처리")) == "학습 > 텍스트 처리"


# --- 제목 ---

def test_import_title_strips_control_characters_and_outer_spaces():
    assert parse_import_title("  pkg/__init__.py\t\n") == "pkg/__init__.py"
    assert parse_import_title("a\x00b\x1fc") == "abc"
    assert parse_import_title("가" * 120) == "가" * 120


@pytest.mark.parametrize("bad", ["", "   ", "\x00\n", "가" * 121, None, 5])
def test_import_title_rejects_blank_or_too_long(bad):
    with pytest.raises(InvalidCategoryRoot) as e:
        parse_import_title(bad)
    assert e.value.field == "title"


# --- 뿌리 아래 ---

def test_subtree_contains_the_root_and_everything_below_it():
    assert subtree_ids(2, NODES) == {2, 3, 4}
    assert subtree_ids(4, NODES) == {4}
    assert subtree_ids(5, NODES) == {5, 6}
    assert subtree_ids(99, NODES) == {99}


# --- 뿌리 강제: 고른 번호 ---

def enforce(category_id, new_path=(), root_path=ROOT_PATH, root_id=3, max_depth=4):
    return enforce_root(category_id, tuple(new_path), root_id=root_id, root_path=root_path,
                        subtree=subtree_ids(root_id, NODES), max_depth=max_depth)


def test_a_chosen_category_inside_the_root_is_kept():
    assert enforce(4) == RootChoice(4, ())
    assert enforce(3) == RootChoice(3, ())


@pytest.mark.parametrize("outside", [1, 2, 5, 6, 99])
def test_a_chosen_category_outside_the_root_becomes_the_root(outside):
    assert enforce(outside) == RootChoice(3, ())


# --- 뿌리 강제: 새 경로 ---

def test_a_new_path_that_starts_with_the_root_names_is_kept():
    assert enforce(None, ("학습", "텍스트 처리", "임베딩")) == RootChoice(None, ("학습", "텍스트 처리", "임베딩"))


def test_root_name_match_ignores_spaces_and_case():
    assert enforce(None, ("학습", "텍스트처리", "A")) == RootChoice(None, ("학습", "텍스트처리", "A"))
    assert enforce(None, ("학습", "TEXT Processing", "A"), ("학습", "text processing")) \
        == RootChoice(None, ("학습", "TEXT Processing", "A"))


def test_a_new_path_that_is_exactly_the_root_is_the_root_itself():
    assert enforce(None, ROOT_PATH) == RootChoice(3, ())


def test_a_new_path_outside_the_root_gets_the_root_names_in_front():
    assert enforce(None, ("연구", "논문")) == RootChoice(None, ("학습", "텍스트 처리", "연구", "논문"))


def test_a_path_that_is_only_the_top_of_the_root_counts_as_outside():
    assert enforce(None, ("학습",)) == RootChoice(None, ("학습", "텍스트 처리", "학습"))


def test_too_deep_result_is_cut_from_the_back():
    assert enforce(None, ("연구", "논문", "표"), max_depth=4) == RootChoice(None, ("학습", "텍스트 처리", "연구", "논문"))
    assert enforce(None, ("연구", "논문"), max_depth=3) == RootChoice(None, ("학습", "텍스트 처리", "연구"))


def test_when_the_root_is_already_at_max_depth_the_root_is_used_as_is():
    assert enforce(None, ("연구", "논문"), max_depth=2) == RootChoice(3, ())
    assert enforce(None, ("연구",), max_depth=1) == RootChoice(3, ())  # 뿌리가 설정 깊이보다 깊어도 같다


def test_no_choice_at_all_falls_back_to_the_root():
    assert enforce(None, ()) == RootChoice(3, ())


# --- 재정리: 합치기 판정 ---

PARENTS = {2: None, 3: 2, 4: 3, 5: None, 6: 5}


def stays(src, into, doc_roots=(), roots_in_use=()):
    return merge_stays_in_root(src=src, into=into, doc_roots=set(doc_roots), roots_in_use=set(roots_in_use),
                               parents=PARENTS)


def test_merge_without_rooted_documents_is_always_fine():
    assert stays(5, 2)


def test_merge_into_the_root_or_below_keeps_the_documents_inside():
    assert stays(4, 3, doc_roots={3})
    assert stays(6, 4, doc_roots={3})
    assert stays(4, 4, doc_roots={3})


def test_merge_that_would_move_a_rooted_document_out_is_refused():
    assert not stays(4, 6, doc_roots={3})
    assert not stays(4, 2, doc_roots={3})  # 위쪽도 뿌리 밖이다


def test_every_root_must_contain_the_target():
    assert stays(4, 4, doc_roots={3, 2})
    assert not stays(4, 3, doc_roots={3, 4})


def test_merging_away_a_category_that_is_a_root_is_refused():
    assert not stays(3, 2, roots_in_use={3})
    assert stays(5, 2, roots_in_use={3})


def test_a_root_that_is_no_longer_active_does_not_restrict():
    # 지워졌거나 합쳐진 뿌리(parents 에 없다)는 "뿌리가 없는 것"이다
    assert stays(4, 6, doc_roots={99})


def test_stays_in_roots_checks_every_live_root():
    assert stays_in_roots(4, {3}, PARENTS) and stays_in_roots(3, {3}, PARENTS)
    assert not stays_in_roots(2, {3}, PARENTS) and not stays_in_roots(6, {3}, PARENTS)
    assert stays_in_roots(6, set(), PARENTS) and stays_in_roots(6, {99}, PARENTS)
