"""FR105 줄 단위 차이 저장: 어떤 글이든 바이트까지 같게 되돌아와야 한다."""
import random
import zlib

import pytest

from app.domain.line_delta import (
    apply_delta, content_hash, decode_delta, encode_delta, make_delta, pack_full, unpack_full,
)

KOREAN = "\n".join(f"{i}번째 줄입니다. 가나다라마바사 {i * 7}" for i in range(300))

SPECIAL = [
    "",
    "\n",
    "\n\n\n",
    "한 줄",
    "끝 줄바꿈 없음",
    "끝 줄바꿈 있음\n",
    "첫째\r\n둘째\r\n셋째",
    "첫째\r\n둘째\r\n셋째\r\n",
    "섞임\r\n줄\n바꿈\r끝",
    "😀 이모지 𝒳 𠮷 non-BMP\n두번째 😀",
    "x" * 200_000,
    ("긴 줄 " * 50_000) + "\n짧은 줄",
    "   \n\t\n  공백만 있는 줄  \n",
]


def roundtrip(base: str, new: str) -> None:
    ops = make_delta(base, new)
    assert apply_delta(base, ops) == new
    assert apply_delta(base, decode_delta(encode_delta(ops))) == new


@pytest.mark.parametrize("base", SPECIAL)
@pytest.mark.parametrize("new", SPECIAL)
def test_roundtrip_between_special_texts(base, new):
    roundtrip(base, new)


def test_one_changed_line_is_a_copy_insert_copy():
    new = KOREAN.replace("150번째", "바뀐")
    ops = make_delta(KOREAN, new)
    inserts = [op for op in ops if op[0] == "insert"]
    assert len(inserts) == 1 and inserts[0][1] == ["바뀐 줄입니다. 가나다라마바사 1050"]
    assert apply_delta(KOREAN, ops) == new


def test_delta_is_much_smaller_than_text():
    new = KOREAN.replace("150번째", "바뀐")
    assert len(encode_delta(make_delta(KOREAN, new))) < len(KOREAN.encode()) / 20


def test_identical_text_is_one_copy():
    assert make_delta(KOREAN, KOREAN) == [("copy", 0, 300)]


def test_trailing_newline_difference_is_kept():
    roundtrip("a\nb", "a\nb\n")
    roundtrip("a\nb\n", "a\nb")
    assert apply_delta("a\nb", make_delta("a\nb", "a\nb\n")) == "a\nb\n"


def test_random_edits_over_many_versions_roundtrip():
    rng = random.Random(20261201)
    alphabet = ["가", "나", "x", "y", "😀", "\r", " ", "\t", "한글", "line"]
    lines = [f"줄 {i} " + "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12))) for i in range(60)]
    text = "\n".join(lines)
    for _ in range(300):
        previous = text
        for _ in range(rng.randint(1, 4)):
            kind = rng.choice(["replace", "insert", "delete", "dup", "move", "blank"])
            i = rng.randrange(len(lines) + 1)
            if kind == "replace" and lines:
                lines[min(i, len(lines) - 1)] = "새 " + str(rng.random())
            elif kind == "insert":
                lines.insert(i, "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 20))))
            elif kind == "delete" and len(lines) > 1:
                del lines[min(i, len(lines) - 1)]
            elif kind == "dup" and lines:
                lines.insert(i, lines[min(i, len(lines) - 1)])
            elif kind == "move" and len(lines) > 4:
                start = i % (len(lines) - 3)
                block = lines[start:start + 3]
                del lines[start:start + 3]
                at = rng.randrange(len(lines) + 1)
                lines[at:at] = block
            elif kind == "blank":
                lines.append("")
        text = "\n".join(lines) + rng.choice(["", "\n", "\r\n"])
        roundtrip(previous, text)


def test_pack_full_roundtrip_and_hash():
    for text in SPECIAL:
        data = pack_full(text)
        assert unpack_full(data) == text
        assert data == zlib.compress(text.encode("utf-8"), 6)
        assert len(content_hash(text)) == 64


def test_hash_differs_for_crlf_and_lf():
    assert content_hash("a\nb") != content_hash("a\r\nb")


def test_bad_delta_is_rejected():
    with pytest.raises(ValueError):
        apply_delta("a\nb", [("copy", 5, 3)])  # 기준 글 밖
    with pytest.raises(ValueError):
        decode_delta(b"not json")
    with pytest.raises(ValueError):
        decode_delta(zlib.compress(b'[["zzz", 1]]'))
