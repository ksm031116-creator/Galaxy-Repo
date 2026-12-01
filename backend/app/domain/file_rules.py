"""올린 파일 규칙 (설계서 §7): 이름 정리, 형식 판별, 압축 폭탄 검사. 표준 라이브러리만 쓴다.

형식은 확장자와 파일 앞부분 표시를 함께 보고 정한다. 맞지 않으면 None(지원하지 않는 형식).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from collections.abc import Iterable

from app.domain.code_files import is_code_file

MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # FR113 (FR01 의 100MB 에서 올림)
MAX_NAME_LENGTH = 200
ZIP_MAX_TOTAL_BYTES = 200 * 1024 * 1024
ZIP_MAX_ENTRIES = 10_000
# pptx·xlsx 는 영상·그림이 든 정상 파일이 수백 MB 일 수 있어 전체 합계로 막지 않는다.
# 실제로 읽는 건 XML 항목뿐이므로 그 합계만 제한한다(압축 폭탄은 XML 쪽으로 만들어야 읽힌다).
ZIP_MAX_XML_BYTES = 50 * 1024 * 1024

_PDF = b"%PDF-"
_ZIP = b"PK\x03\x04"
_OLE = b"\xd0\xcf\x11\xe0"
_TEXT_EXT = {"txt": "txt", "md": "md", "markdown": "md"}


def sanitize_file_name(name: str) -> str:
    """줄바꿈·경로 문자를 지운다. 이름 앞의 폴더 부분은 버린다."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    if base in ("", ".", ".."):
        return "file"
    base = base.replace("..", "")
    if not base:
        return "file"
    if len(base) > MAX_NAME_LENGTH:
        stem, dot, ext = base.rpartition(".")
        if dot and 0 < len(ext) <= 10:
            base = stem[: MAX_NAME_LENGTH - len(ext) - 1] + "." + ext
        else:
            base = base[:MAX_NAME_LENGTH]
    return base


def title_from_name(name: str) -> str:
    stem, dot, _ = name.rpartition(".")
    return stem if dot and stem else name


def detect_format(file_name: str, head: bytes) -> str | None:
    ext = file_name.rpartition(".")[2].lower() if "." in file_name else ""
    if ext == "pdf":
        return "pdf" if head.startswith(_PDF) else None
    if ext in ("docx", "hwpx"):
        return ext if head.startswith(_ZIP) else None
    if ext in ("pptx", "xlsx"):  # 암호를 건 파일은 ZIP 이 아니라 OLE 상자에 담긴다 -> 변환기가 convert.encrypted
        return ext if head.startswith((_ZIP, _OLE)) else None
    if ext == "hwp":
        return "hwp" if head.startswith(_OLE) else None
    if ext in _TEXT_EXT:
        return _TEXT_EXT[ext]
    if is_code_file(file_name):
        return "code"
    return None


@dataclass(frozen=True)
class ZipEntry:
    size: int
    name: str = ""


def zip_is_safe(entries: Iterable[ZipEntry]) -> bool:
    count = 0
    total = 0
    for e in entries:
        count += 1
        total += e.size
        if count > ZIP_MAX_ENTRIES or total > ZIP_MAX_TOTAL_BYTES:
            return False
    return True


def zip_xml_is_safe(entries: Iterable[ZipEntry]) -> bool:
    """항목 수와, XML 항목(.xml·.rels)의 크기 합계만 본다. 미디어 항목은 크기에 세지 않는다."""
    count = 0
    xml_total = 0
    for e in entries:
        count += 1
        if e.name.lower().endswith((".xml", ".rels")):
            xml_total += e.size
        if count > ZIP_MAX_ENTRIES or xml_total > ZIP_MAX_XML_BYTES:
            return False
    return True
