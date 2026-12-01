"""FR104 코드·설정 파일 변환 규칙."""
import json

import pytest

from app.domain.chunking import chunk_markdown
from app.domain.code_files import (
    LANGUAGES, code_to_markdown, decode_text, extension, fence, is_code_file, notebook_to_markdown, unfence,
)
from app.domain.file_rules import detect_format

DESIGN_EXTENSIONS = ("py js jsx ts tsx java kt c h cpp cs go rs rb php swift sql sh ps1 json yaml yml toml ini xml "
                     "html css scss ipynb log").split()


def test_every_extension_of_the_design_is_accepted():
    assert set(DESIGN_EXTENSIONS) == set(LANGUAGES)
    for ext in DESIGN_EXTENSIONS:
        assert is_code_file(f"x.{ext}") and detect_format(f"x.{ext.upper()}", b"anything") == "code"


def test_other_files_are_not_code():
    assert not is_code_file("a.exe") and not is_code_file("noext") and detect_format("a.exe", b"x") is None
    assert detect_format("a.md", b"") == "md" and detect_format("a.pdf", b"%PDF-1") == "pdf"


def test_python_becomes_a_fenced_block_with_language_name():
    md = code_to_markdown("a.py", "x = 1\n# comment\n")
    assert md == "```python\nx = 1\n# comment\n```\n"


def test_file_without_trailing_newline_gets_closing_fence_on_its_own_line():
    assert code_to_markdown("a.sh", "echo hi") == "```bash\necho hi\n```\n"


def test_empty_file():
    assert code_to_markdown("a.json", "") == "```json\n```\n"


def test_fence_is_longer_than_backticks_inside():
    md = fence("a = '```'\n", "python")
    assert md.startswith("````python\n") and md.endswith("````\n")


def test_decode_prefers_utf8_then_cp949():
    assert decode_text("한글".encode("utf-8")) == "한글"
    assert decode_text("﻿한글".encode("utf-8")) == "한글"
    assert decode_text("한글 코드".encode("cp949")) == "한글 코드"
    with pytest.raises(ValueError):
        decode_text(b"\xff\xfe\x00\x81")


def test_notebook_keeps_markdown_and_code_cells_only():
    nb = {"metadata": {"language_info": {"name": "python"}}, "cells": [
        {"cell_type": "markdown", "source": ["# 제목\n", "설명"]},
        {"cell_type": "code", "source": "print(1)", "outputs": [{"text": "SECRET OUTPUT"}]},
        {"cell_type": "raw", "source": "raw text"}]}
    md = notebook_to_markdown(json.dumps(nb))
    assert "# 제목\n설명" in md and "```python\nprint(1)\n```" in md
    assert "SECRET OUTPUT" not in md and "raw text" not in md


def test_broken_notebook_is_rejected():
    for bad in ("not json", "[]", '{"nocells": 1}'):
        with pytest.raises(ValueError):
            notebook_to_markdown(bad)


def test_chunker_keeps_comments_inside_fence_out_of_headings():
    code = "# 이것은 주석이지 제목이 아니다\n" + "\n".join(f"value_{i} = {i}" for i in range(80)) + "\n"
    chunks = chunk_markdown(code_to_markdown("a.py", code))
    assert chunks and all(c.heading_path == "" for c in chunks)
    assert "value_0 = 0" in chunks[0].text and all(len(c.text) <= 300 for c in chunks)


def test_chunker_handles_one_very_long_line():
    chunks = chunk_markdown(code_to_markdown("a.min.js", "var a=" + "1+" * 5000 + "1;"))
    assert len(chunks) > 1 and all(len(c.text) <= 300 for c in chunks)


def test_extension_helper():
    assert extension("a.b.PY") == "py" and extension("none") == ""


def test_unfence_returns_the_code_inside_a_single_fence():
    assert unfence(fence("a = 1\nb = 2\n", "python")) == "a = 1\nb = 2\n"
    assert unfence(code_to_markdown("a.sh", "echo hi")) == "echo hi\n"  # 끝 줄바꿈은 변환 때 붙은 그대로
    assert unfence(code_to_markdown("a.json", "")) == ""
    assert unfence(fence("a = '```'\n", "python")) == "a = '```'\n"  # 안에 백틱이 있어 울타리가 길어진 경우


def test_unfence_is_none_when_the_text_is_not_exactly_one_fence():
    notebook = notebook_to_markdown(json.dumps({"cells": [{"cell_type": "markdown", "source": "설명"},
                                                          {"cell_type": "code", "source": "x = 1"}]}))
    for text in (None, "", "그냥 글\n", "# 제목\n\n```python\na\n```\n", "```python\na\n```\nmore\n",
                 "```python\na\n", "```python\na\n````\n", "```python\na\n```\n\n```python\nb\n```\n", notebook):
        assert unfence(text) is None, text
