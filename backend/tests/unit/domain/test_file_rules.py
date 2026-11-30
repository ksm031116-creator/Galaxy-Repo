"""올린 파일 규칙: 이름 정리, 형식 판별, 압축 폭탄 검사 (설계 §7)."""
import pytest

from app.domain.file_rules import ZipEntry, detect_format, sanitize_file_name, zip_is_safe


def test_sanitize_removes_path_and_newlines():
    assert sanitize_file_name("../../etc/pass\nwd.txt") == "passwd.txt"
    assert sanitize_file_name("C:\\a\\b\\보고서.pdf") == "보고서.pdf"
    assert sanitize_file_name("a\r\nb.md") == "ab.md"


def test_sanitize_empty_falls_back():
    assert sanitize_file_name("..") == "file"
    assert sanitize_file_name("") == "file"


def test_sanitize_truncates_long_names_keeping_extension():
    name = sanitize_file_name("가" * 400 + ".pdf")
    assert len(name) <= 200 and name.endswith(".pdf")


@pytest.mark.parametrize(
    "name,head,expected",
    [
        ("a.pdf", b"%PDF-1.7", "pdf"),
        ("a.docx", b"PK\x03\x04", "docx"),
        ("a.hwpx", b"PK\x03\x04", "hwpx"),
        ("a.hwp", b"\xd0\xcf\x11\xe0", "hwp"),
        ("a.md", b"# hi", "md"),
        ("a.markdown", b"# hi", "md"),
        ("a.txt", b"hello", "txt"),
        ("A.PDF", b"%PDF-", "pdf"),
    ],
)
def test_detect_format(name, head, expected):
    assert detect_format(name, head) == expected


@pytest.mark.parametrize(
    "name,head",
    [
        ("a.pdf", b"not a pdf"),  # 이름만 바꾼 파일
        ("a.docx", b"%PDF-1.4"),
        ("a.hwp", b"PK\x03\x04"),
        ("a.html", b"<html>"),
        ("a.svg", b"<svg>"),
        ("noext", b"zzz"),
        ("a.exe", b"MZ"),
    ],
)
def test_detect_format_unsupported(name, head):
    assert detect_format(name, head) is None


def test_zip_safe_limits():
    ok = [ZipEntry(size=1000) for _ in range(10)]
    assert zip_is_safe(ok)
    assert not zip_is_safe([ZipEntry(size=1)] * 10_001)
    assert zip_is_safe([ZipEntry(size=1)] * 10_000)
    assert not zip_is_safe([ZipEntry(size=100 * 1024 * 1024), ZipEntry(size=101 * 1024 * 1024)])
    assert zip_is_safe([ZipEntry(size=200 * 1024 * 1024)])
