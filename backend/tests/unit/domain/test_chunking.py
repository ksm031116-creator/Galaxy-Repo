import pytest

from app.domain.chunking import Chunk, build_meta_chunk, chunk_markdown


def test_empty_and_whitespace_give_no_chunks():
    assert chunk_markdown("") == []
    assert chunk_markdown("  \n\n ") == []


def test_short_text_is_one_chunk_ord_one():
    chunks = chunk_markdown("짧은 글입니다.")
    assert chunks == [Chunk(ord=1, heading_path="", text="짧은 글입니다.")]


def test_headings_make_separate_chunks_with_path():
    md = "# 제목\n본문 하나.\n\n## 소제목\n본문 둘.\n\n# 다른 제목\n본문 셋."
    chunks = chunk_markdown(md)
    assert [c.heading_path for c in chunks] == ["제목", "제목 > 소제목", "다른 제목"]
    assert [c.ord for c in chunks] == [1, 2, 3]
    assert chunks[0].text == "본문 하나."


def test_long_section_split_at_paragraph_boundaries():
    paras = ["가" * 120 for _ in range(4)]
    chunks = chunk_markdown("\n\n".join(paras), size=300, overlap=60)
    assert len(chunks) >= 2
    assert all(len(c.text) <= 300 for c in chunks)
    assert chunks[0].text.startswith("가" * 120)


def test_long_paragraph_split_at_sentence_boundaries():
    para = "이것은 한 문장입니다. " * 40
    chunks = chunk_markdown(para, size=300, overlap=60)
    assert len(chunks) >= 2
    assert all(len(c.text) <= 300 for c in chunks)
    assert chunks[0].text.endswith("입니다.")


def test_overlap_repeats_tail_of_previous_chunk():
    para = "".join(f"문장{i:03d}입니다. " for i in range(60))
    chunks = chunk_markdown(para, size=300, overlap=60)
    assert len(chunks) >= 2
    for prev, nxt in zip(chunks, chunks[1:]):
        assert prev.text[-20:] in nxt.text[:80]


def test_text_without_any_boundary_is_hard_split():
    chunks = chunk_markdown("가" * 1000, size=300, overlap=60)
    assert len(chunks) >= 4
    assert all(len(c.text) <= 300 for c in chunks)


def test_sizes_are_parameters():
    text = "\n\n".join(["나" * 40] * 6)
    small = chunk_markdown(text, size=100, overlap=10)
    big = chunk_markdown(text, size=1000, overlap=10)
    assert len(big) == 1
    assert len(small) > 1


def test_invalid_parameters():
    with pytest.raises(ValueError):
        chunk_markdown("x", size=0)
    with pytest.raises(ValueError):
        chunk_markdown("x", size=100, overlap=100)
    with pytest.raises(ValueError):
        chunk_markdown("x", size=100, overlap=-1)


def test_very_long_input_terminates_and_is_deterministic():
    text = ("브랜드 사례는 다음과 같다. " * 50 + "\n\n") * 400
    a = chunk_markdown(text)
    b = chunk_markdown(text)
    assert a == b
    assert len(a) > 100
    assert all(len(c.text) <= 300 for c in a)


def test_no_text_is_lost_without_overlap():
    text = "\n\n".join(f"문단 {i} " + "다" * 90 for i in range(10))
    chunks = chunk_markdown(text, size=300, overlap=0)
    joined = "".join(c.text.replace("\n", "").replace(" ", "") for c in chunks)
    assert joined == text.replace("\n", "").replace(" ", "")


def test_meta_chunk_has_ord_zero_and_all_fields():
    m = build_meta_chunk("보고서.pdf", "브랜드 사례", "요약문", ["브랜드", "마케팅"])
    assert m.ord == 0
    assert m.heading_path == ""
    for part in ("보고서.pdf", "브랜드 사례", "요약문", "브랜드", "마케팅"):
        assert part in m.text


def test_meta_chunk_with_only_file_name():
    m = build_meta_chunk("a.hwp", None, None, None)
    assert m.ord == 0
    assert m.text == "a.hwp"


def test_meta_chunk_skips_blank_parts():
    m = build_meta_chunk("a.hwp", "  ", "", [])
    assert m.text == "a.hwp"


# --- 리뷰에서 찾은 버그 재현 ---
import time


def test_pathological_heading_line_does_not_backtrack():
    start = time.perf_counter()
    chunks = chunk_markdown("# a" + " " * 20000 + "x\n본문")
    assert time.perf_counter() - start < 1.0
    assert chunks[0].heading_path.startswith("a")


def test_heading_keeps_trailing_hash_of_word():
    assert chunk_markdown("# C#\n본문")[0].heading_path == "C#"
    assert chunk_markdown("## F# 입문\n본문")[0].heading_path == "F# 입문"


def test_closing_hash_run_after_space_is_trimmed():
    assert chunk_markdown("# 제목 ##\n본문")[0].heading_path == "제목"
    assert chunk_markdown("# 제목 #  \n본문")[0].heading_path == "제목"


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_hash_lines_inside_fenced_code_are_not_headings(fence):
    md = f"# 제목\n설명\n{fence}python\n# 주석입니다\nprint(1)\n{fence}\n뒤 글"
    chunks = chunk_markdown(md)
    assert len(chunks) == 1
    assert chunks[0].heading_path == "제목"
    assert "# 주석입니다" in chunks[0].text
    assert "뒤 글" in chunks[0].text


def test_heading_after_closed_fence_is_a_heading_again():
    md = "```\n# 코드\n```\n# 진짜 제목\n본문"
    chunks = chunk_markdown(md)
    assert [c.heading_path for c in chunks] == ["", "진짜 제목"]


def test_overlap_seam_has_a_space_and_size_is_kept():
    para = "".join(f"항목{i:03d}브랜드" for i in range(80))  # 문장부호 없는 긴 글
    chunks = chunk_markdown(para, size=100, overlap=20)
    assert len(chunks) >= 3
    assert all(len(c.text) <= 100 for c in chunks)
    for prev, nxt in zip(chunks, chunks[1:]):
        tail = nxt.text.split(" ", 1)[0]
        assert " " in nxt.text
        assert prev.text.endswith(tail)


def test_overlap_close_to_size_still_respects_size():
    chunks = chunk_markdown("가" * 200, size=10, overlap=9)
    assert all(len(c.text) <= 10 for c in chunks)
    chunks = chunk_markdown("가" * 200, size=10, overlap=8)
    assert all(len(c.text) <= 10 for c in chunks)


def test_index_text_contains_heading_path_and_body():
    c = chunk_markdown("# 계약\n## 해지\n해지 조건은 다음과 같다.")[-1]
    assert c.text == "해지 조건은 다음과 같다."
    assert "계약" in c.index_text and "해지" in c.index_text
    assert c.index_text.endswith("해지 조건은 다음과 같다.")


def test_index_text_without_heading_is_text():
    assert Chunk(ord=1, heading_path="", text="본문").index_text == "본문"
    assert build_meta_chunk("a.md", "t", None, None).index_text == "a.md\nt"


def test_heading_only_section_makes_a_chunk():
    chunks = chunk_markdown("# 예산 계획\n")
    assert len(chunks) == 1
    assert chunks[0].heading_path == "예산 계획"
    assert chunks[0].text == ""
    assert chunks[0].index_text == "예산 계획"


def test_heading_only_before_subheading_makes_a_chunk():
    chunks = chunk_markdown("# 큰 제목\n## 작은 제목\n본문")
    assert [c.heading_path for c in chunks] == ["큰 제목", "큰 제목 > 작은 제목"]
