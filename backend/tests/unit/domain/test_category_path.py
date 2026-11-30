"""다단계 카테고리 경로 풀이 (FR12)."""
from app.domain.category_path import child_center, clean_path, clamp_max_depth, name_key, resolve_path

TREE = [(1, None, "미분류"), (2, None, "마케팅"), (3, 2, "브랜드"), (4, 3, "사례"), (5, None, "여행")]


def test_name_key_ignores_case_and_all_whitespace():
    assert name_key("Brand  Cases") == name_key("brand cases") == name_key("BRANDCASES")
    assert name_key("브랜드 사례") == name_key("브랜드사례")


def test_existing_full_path_is_reused_with_different_case_and_spacing():
    r = resolve_path(["마케팅", " 브랜드 ", "사례"], TREE)
    assert r.parent_id == 4 and r.to_create == () and r.is_existing
    r = resolve_path(["MARKETING"], [(9, None, "marketing")])
    assert r.parent_id == 9 and r.to_create == ()


def test_new_node_at_each_level():
    assert resolve_path(["건강"], TREE).to_create == ("건강",)  # 맨 위
    r = resolve_path(["마케팅", "SNS"], TREE)  # 2단계
    assert (r.parent_id, r.to_create) == (2, ("SNS",))
    r = resolve_path(["마케팅", "브랜드", "로고"], TREE)  # 3단계
    assert (r.parent_id, r.to_create) == (3, ("로고",))
    r = resolve_path(["마케팅", "브랜드", "사례", "커피"], TREE)  # 4단계
    assert (r.parent_id, r.to_create) == (4, ("커피",))
    r = resolve_path(["새", "아래", "더아래"], TREE)  # 전부 새로
    assert (r.parent_id, r.to_create) == (None, ("새", "아래", "더아래"))


def test_same_name_under_a_different_parent_is_not_reused():
    r = resolve_path(["여행", "브랜드"], TREE)
    assert (r.parent_id, r.to_create) == (5, ("브랜드",))


def test_nothing_is_created_under_the_protected_category():
    r = resolve_path(["미분류", "뭔가"], TREE, protected_ids=[1])
    assert r.parent_id == 1 and r.to_create == ()


def test_clean_path_truncates_at_max_depth_and_stops_at_a_bad_name():
    assert clean_path(["a", "b", "c", "d", "e"], 4) == ("a", "b", "c", "d")
    assert clean_path(["a", "b"], 1) == ("a",)
    assert clean_path(["a", "x" * 31, "c"], 4) == ("a",)
    assert clean_path(["<b>", "c"], 4) == ("b", "c")  # 표시 문자는 지운다
    assert clean_path(["", "c"], 4) == ()
    assert clean_path("a", 4) == () and clean_path(None, 4) == ()


def test_max_depth_is_clamped():
    assert clamp_max_depth(None) == 4 and clamp_max_depth(0) == 1 and clamp_max_depth(9) == 4
    assert clamp_max_depth(2) == 2 and clamp_max_depth(True) == 4


def test_child_center_is_deterministic_and_near_the_parent():
    parent = (100.0, 0.0, -40.0)
    a = child_center(parent, 7, 2)
    assert a == child_center(parent, 7, 2)
    d = ((a[0] - 100) ** 2 + (a[2] + 40) ** 2) ** 0.5
    assert abs(d - 70.0) < 1e-9 and a[1] == 0.0
    deeper = child_center(parent, 7, 3)
    assert ((deeper[0] - 100) ** 2 + (deeper[2] + 40) ** 2) ** 0.5 < d
    assert child_center(parent, 8, 2) != a
