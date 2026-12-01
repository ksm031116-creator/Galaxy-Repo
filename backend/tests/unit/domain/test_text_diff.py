"""FR102 줄 단위 차이 (계약의 hunks 모양)."""
from app.domain.text_diff import body_diff, count_changes, split_lines

DOC = "\n".join(f"{i}번째 줄: 가나다 라마바" for i in range(1, 21)) + "\n"


def ops(diff):
    return [(x["op"], x["old_no"], x["new_no"], x["text"]) for h in diff["hunks"] for x in h["lines"]]


def test_one_changed_line_shows_minus_plus_with_three_lines_of_context():
    new = DOC.replace("10번째 줄: 가나다 라마바", "10번째 줄: 고친 줄")
    d = body_diff(DOC, new)
    assert d["comparable"] and d["added"] == 1 and d["removed"] == 1 and not d["truncated"]
    assert len(d["hunks"]) == 1
    h = d["hunks"][0]
    assert (h["old_start"], h["old_lines"], h["new_start"], h["new_lines"]) == (7, 7, 7, 7)
    assert [o[0] for o in ops(d)] == [" ", " ", " ", "-", "+", " ", " ", " "]
    assert ops(d)[3] == ("-", 10, None, "10번째 줄: 가나다 라마바")
    assert ops(d)[4] == ("+", None, 10, "10번째 줄: 고친 줄")


def test_change_at_first_line_has_no_leading_context():
    d = body_diff(DOC, DOC.replace("1번째 줄", "첫", 1))
    h = d["hunks"][0]
    assert h["old_start"] == 1 and ops(d)[0][0] == "-" and ops(d)[1][0] == "+"
    assert [o[0] for o in ops(d)] == ["-", "+", " ", " ", " "]


def test_change_at_last_line_has_no_trailing_context():
    d = body_diff(DOC, DOC.replace("20번째 줄: 가나다 라마바", "끝"))
    assert [o[0] for o in ops(d)] == [" ", " ", " ", "-", "+"]
    assert ops(d)[-1] == ("+", None, 20, "끝")


def test_far_apart_changes_make_two_hunks():
    new = DOC.replace("3번째", "셋째").replace("18번째", "열여덟째")
    assert len(body_diff(DOC, new)["hunks"]) == 2


def test_whitespace_only_change_is_a_change():
    d = body_diff("a\nb\nc\n", "a\nb \nc\n")
    assert d["added"] == 1 and d["removed"] == 1
    assert ("-", 2, None, "b") in ops(d) and ("+", None, 2, "b ") in ops(d)


def test_crlf_to_lf_change_is_visible():
    d = body_diff("a\r\nb\r\n", "a\nb\n")
    assert d["added"] == 2 and d["removed"] == 2


def test_moved_block_is_shown_as_removal_and_addition():
    old = "\n".join(["가", "나", "다", "라", "마", "바", "사"]) + "\n"
    new = "\n".join(["라", "마", "가", "나", "다", "바", "사"]) + "\n"
    d = body_diff(old, new)
    assert d["added"] == d["removed"] and d["added"] > 0
    assert [x[3] for x in ops(d) if x[0] == "+"] != []


def test_first_commit_diffs_against_nothing():
    d = body_diff(None, "가\n나\n", first=True)
    assert d["comparable"] and d["added"] == 2 and d["removed"] == 0
    assert ops(d) == [("+", None, 1, "가"), ("+", None, 2, "나")]
    h = d["hunks"][0]
    assert (h["old_start"], h["old_lines"], h["new_start"], h["new_lines"]) == (0, 0, 1, 2)


def test_no_text_is_not_comparable():
    for old, new in ((None, "x"), ("x", None), (None, None)):
        d = body_diff(old, new)
        assert d == {"comparable": False, "added": 0, "removed": 0, "truncated": False, "old_total_lines": 0,
                     "new_total_lines": 0, "hunks": []}
    assert body_diff(None, None, first=True)["comparable"] is False


def test_identical_text_has_no_hunks():
    d = body_diff(DOC, DOC)
    assert d["comparable"] and d["hunks"] == [] and d["added"] == 0


def test_text_without_trailing_newline_has_no_phantom_line():
    assert split_lines("a\nb") == ["a", "b"] == split_lines("a\nb\n")
    assert split_lines("") == []
    assert body_diff("a\nb", "a\nb\n")["hunks"] == []


def test_truncated_above_5000_lines():
    big = "\n".join(str(i) for i in range(6000))
    d = body_diff("", big, first=True)
    assert d["truncated"] and d["added"] == 5000
    assert sum(len(h["lines"]) for h in d["hunks"]) == 5000
    assert body_diff(big, big)["truncated"] is True


def test_exactly_5000_lines_is_not_truncated():
    text = "\n".join(str(i) for i in range(5000))
    assert body_diff(None, text, first=True)["truncated"] is False


def test_count_changes_matches_diff():
    new = DOC.replace("10번째", "열").replace("11번째", "열하나") + "추가\n"
    d = body_diff(DOC, new)
    assert count_changes(DOC, new) == (d["added"], d["removed"]) == (3, 2)


def test_total_line_counts_allow_folding_the_rest():
    new = DOC.replace("10번째", "열")
    d = body_diff(DOC, new)
    assert d["old_total_lines"] == d["new_total_lines"] == 20
    assert body_diff(None, "가\n나\n", first=True)["old_total_lines"] == 0
    assert body_diff(None, "가\n나\n", first=True)["new_total_lines"] == 2
