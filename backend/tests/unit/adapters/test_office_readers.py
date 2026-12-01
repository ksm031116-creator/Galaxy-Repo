"""FR110·FR111: .pptx·.xlsx 읽기. 글이 든 XML 항목만 읽는다."""
import zipfile

import pytest

from app.adapters.outbound.converters.office_readers import read_pptx, read_xlsx
from app.application.ports.ingest import ConversionError
from tests.office_samples import Date, Formula, make_pptx, make_xlsx


def pptx(tmp_path, slides, **kw):
    p = tmp_path / "a.pptx"
    make_pptx(str(p), slides, **kw)
    return read_pptx(str(p))[0]


def xlsx(tmp_path, sheets, **kw):
    p = tmp_path / "a.xlsx"
    make_xlsx(str(p), sheets, **kw)
    return read_xlsx(str(p))[0]


# --- pptx ---
def test_pptx_slides_have_numbered_headings_with_titles(tmp_path):
    md = pptx(tmp_path, [{"title": "개요", "body": ["첫 문단", "둘째 문단"]}, {"title": "결론", "body": ["끝"]}])
    assert "## 슬라이드 1: 개요" in md and "## 슬라이드 2: 결론" in md
    assert md.index("첫 문단") < md.index("둘째 문단") < md.index("## 슬라이드 2")


def test_pptx_slide_without_title_has_plain_heading(tmp_path):
    md = pptx(tmp_path, [{"body": ["제목 없는 글"]}])
    assert "## 슬라이드 1\n" in md and "슬라이드 1:" not in md and "제목 없는 글" in md


def test_pptx_follows_presentation_order_not_file_numbers(tmp_path):
    md = pptx(tmp_path, [{"title": "A", "body": ["가"]}, {"title": "B", "body": ["나"]}], file_order=[2, 1])
    assert md.index("## 슬라이드 1: A") < md.index("## 슬라이드 2: B")
    assert md.index("가") < md.index("나")


def test_pptx_list_levels_become_indented_bullets(tmp_path):
    md = pptx(tmp_path, [{"title": "t", "body": [("항목", 0, True), ("하위", 1, True), "그냥 글"]}])
    assert "- 항목\n  - 하위" in md and "\n그냥 글" in md and "- 그냥 글" not in md


def test_pptx_table_and_notes(tmp_path):
    md = pptx(tmp_path, [{"title": "t", "table": [["이름", "값"], ["a|b", "1"]], "notes": "발표 때 강조"}])
    assert "| 이름 | 값 |" in md and "| --- | --- |" in md and "a\\|b" in md
    assert "> 노트: 발표 때 강조" in md and "‹#›" not in md


def test_pptx_with_sections_reads_each_slide_once(tmp_path):
    # PowerPoint 에서 "구역"을 나눈 파일: 확장 목록 안에도 sldId 가 있지만 관계 번호(r:id)가 없다.
    # 실제 발표 자료 하나가 이 때문에 "깨진 파일"로 끝났다(BUGFIX_LOG 2026-12-01).
    md = pptx(tmp_path, [{"title": "첫 장", "body": ["하나"]}, {"title": "둘째 장", "body": ["둘"]}], sections=True)
    assert md.count("## 슬라이드") == 2
    assert "## 슬라이드 1: 첫 장" in md and "## 슬라이드 2: 둘째 장" in md


def test_pptx_empty_presentation(tmp_path):
    assert pptx(tmp_path, []).strip() == ""


def test_pptx_ignores_big_media_entries(tmp_path):
    md = pptx(tmp_path, [{"title": "영상", "body": ["본문"]}], media_bytes=5 * 1024 * 1024)
    assert "본문" in md


def test_pptx_broken_zip_is_corrupt(tmp_path):
    p = tmp_path / "x.pptx"
    p.write_bytes(b"PK\x03\x04 not a zip")
    with pytest.raises(ConversionError) as e:
        read_pptx(str(p))
    assert e.value.code == "convert.corrupt"


def test_pptx_without_presentation_xml_is_corrupt(tmp_path):
    p = tmp_path / "x.pptx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("hello.txt", "x")
    with pytest.raises(ConversionError) as e:
        read_pptx(str(p))
    assert e.value.code == "convert.corrupt"


# --- xlsx ---
def test_xlsx_sheets_become_headings_and_tables(tmp_path):
    md = xlsx(tmp_path, [{"name": "매출", "rows": [["월", "금액"], ["1월", 100], ["2월", 2.5]]},
                         {"name": "메모", "rows": [["a"]]}])
    assert "## 매출" in md and "## 메모" in md
    assert "| 월 | 금액 |" in md and "| 1월 | 100 |" in md and "| 2월 | 2.5 |" in md


def test_xlsx_empty_sheet(tmp_path):
    md = xlsx(tmp_path, [{"name": "빈", "rows": []}])
    assert "## 빈" in md and "(빈 시트)" in md


def test_xlsx_hidden_sheet_is_included(tmp_path):
    md = xlsx(tmp_path, [{"name": "숨김", "rows": [["비밀글"]], "hidden": True}])
    assert "## 숨김" in md and "비밀글" in md


def test_xlsx_truncates_rows_with_notice(tmp_path):
    rows = [["h"]] + [[f"r{i}"] for i in range(1, 300)]
    md = xlsx(tmp_path, [{"name": "큰", "rows": rows}])
    assert "r199" in md and "r200" not in md
    assert "300행 중 200행만 넣었습니다" in md


def test_xlsx_truncates_columns_with_notice(tmp_path):
    md = xlsx(tmp_path, [{"name": "넓은", "rows": [[f"c{i}" for i in range(45)]]}])
    assert "c29" in md and "c30" not in md
    assert "45열 중 30열만 넣었습니다" in md


def test_xlsx_exact_limits_have_no_notice(tmp_path):
    md = xlsx(tmp_path, [{"name": "딱", "rows": [[f"c{i}" for i in range(30)]] * 200}])
    assert "넣었습니다" not in md


def test_xlsx_cell_pipe_and_newline_do_not_break_table(tmp_path):
    md = xlsx(tmp_path, [{"name": "s", "rows": [["h1", "h2"], ["a|b", "줄1\n줄2"]]}])
    assert "| a\\|b | 줄1 줄2 |" in md


def test_xlsx_formula_uses_cached_value(tmp_path):
    md = xlsx(tmp_path, [{"name": "s", "rows": [["합", "글"], [Formula("SUM(A1:A2)", 42), Formula("A1&\"x\"", "합x")]]}])
    assert "| 42 | 합x |" in md and "SUM" not in md


def test_xlsx_dates_and_booleans(tmp_path):
    md = xlsx(tmp_path, [{"name": "s", "rows": [["날짜", "참"], [Date(46000), True]]}])
    assert "| 2025-12-09 | TRUE |" in md


def test_xlsx_ignores_big_media_entries(tmp_path):
    md = xlsx(tmp_path, [{"name": "s", "rows": [["x"]]}], media_bytes=5 * 1024 * 1024)
    assert "## s" in md


def test_xlsx_broken_zip_is_corrupt(tmp_path):
    p = tmp_path / "x.xlsx"
    p.write_bytes(b"PK\x03\x04 not a zip")
    with pytest.raises(ConversionError) as e:
        read_xlsx(str(p))
    assert e.value.code == "convert.corrupt"
