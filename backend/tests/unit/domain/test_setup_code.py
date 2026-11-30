"""FR50 설정 코드: 지문만 저장하고, 비교는 시간으로 답을 짐작할 수 없게 한다."""
from app.domain import setup_code as s


def test_hash_is_sha256_hex_of_normalized_code():
    h = s.hash_code("ABCD-EFGH-JKLM-NPQR")
    assert len(h) == 64 and h == s.hash_code("abcd efgh jklm npqr") == s.hash_code(" ABCDEFGHJKLMNPQR ")


def test_matches_only_the_right_code():
    stored = s.hash_code("ABCD-EFGH-JKLM-NPQR")
    assert s.matches("abcd-efgh-jklm-npqr", stored)
    assert not s.matches("ABCD-EFGH-JKLM-NPQS", stored)
    assert not s.matches("", stored)
    assert not s.matches("ABCD-EFGH-JKLM-NPQR", None)
    assert not s.matches("ABCD-EFGH-JKLM-NPQR", "")


def test_matches_is_not_fooled_by_the_hash_itself():
    stored = s.hash_code("ABCD-EFGH-JKLM-NPQR")
    assert not s.matches(stored, stored)  # 저장된 지문을 코드로 내면 안 된다


def test_format_groups_a_code_for_display():
    assert s.format_code("ABCDEFGHJKLMNPQR") == "ABCD-EFGH-JKLM-NPQR"
