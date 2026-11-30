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
