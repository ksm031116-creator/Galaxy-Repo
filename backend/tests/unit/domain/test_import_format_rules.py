"""FR110~FR113: 새 형식 판별, 올리기 한도, XML 합계 검사."""
import pytest

from app.domain.file_rules import MAX_UPLOAD_BYTES, ZipEntry, detect_format, zip_xml_is_safe


def test_upload_limit_is_200mb():
    assert MAX_UPLOAD_BYTES == 200 * 1024 * 1024


@pytest.mark.parametrize("name,head,expected", [
    ("a.pptx", b"PK\x03\x04", "pptx"), ("a.xlsx", b"PK\x03\x04", "xlsx"), ("A.PPTX", b"PK\x03\x04", "pptx"),
    ("a.pptx", b"\xd0\xcf\x11\xe0", "pptx"),  # 암호 건 OOXML 은 OLE 상자에 든다 -> 변환기가 convert.encrypted
    ("a.xlsx", b"\xd0\xcf\x11\xe0", "xlsx"), ("a.log", b"2026-01-01 start", "code"),
])
def test_detect_format_office_and_log(name, head, expected):
    assert detect_format(name, head) == expected


def test_detect_format_office_with_wrong_head_is_unsupported():
    assert detect_format("a.pptx", b"%PDF-1.4") is None and detect_format("a.xlsx", b"hello") is None


def test_zip_xml_budget_counts_only_xml_entries():
    mb = 1024 * 1024
    video = ZipEntry(size=300 * mb, name="ppt/media/movie.mp4")
    assert zip_xml_is_safe([video, ZipEntry(size=10 * mb, name="ppt/slides/slide1.xml")])
    assert zip_xml_is_safe([ZipEntry(size=50 * mb, name="ppt/slides/slide1.xml")])
    assert not zip_xml_is_safe([ZipEntry(size=30 * mb, name="a.xml"), ZipEntry(size=21 * mb, name="b.xml.rels")])
    assert not zip_xml_is_safe([ZipEntry(size=1, name="x.bin")] * 10_001)
