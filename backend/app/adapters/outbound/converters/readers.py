"""형식별 읽기 함수. 자식 프로그램(child.py) 안에서만 불린다. 입력은 파일 경로, 출력은 (markdown, 품질 메모)."""
import re
import zipfile
from xml.etree import ElementTree as ET

from app.application.ports.ingest import ConversionError

MIN_PDF_TEXT_CHARS = 20


def read_text(path: str) -> str:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ConversionError("convert.encoding")


def read_code(path: str, file_name: str) -> str:
    from app.domain.code_files import code_to_markdown, decode_text

    with open(path, "rb") as f:
        raw = f.read()
    try:
        return code_to_markdown(file_name, decode_text(raw))
    except ValueError as exc:
        raise ConversionError("convert.encoding" if "encoding" in str(exc) else "convert.corrupt", str(exc)) from exc


def read_pdf(path: str) -> tuple[str, str | None]:
    import pymupdf
    import pymupdf4llm

    # 레이아웃 모델(onnxruntime)은 메모리 제한 안에서 못 뜨고 느리다(S3 관찰). 글자 추출만 쓴다.
    pymupdf4llm.use_layout(False)
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ConversionError("convert.corrupt", str(exc)) from exc
    if doc.needs_pass:
        raise ConversionError("convert.encrypted")
    try:
        md = pymupdf4llm.to_markdown(doc)
    except Exception as exc:
        raise ConversionError("convert.corrupt", str(exc)) from exc
    letters = re.sub(r"[\W_]+", "", md)
    if len(letters) < MIN_PDF_TEXT_CHARS:
        return "", "convert.scanned"  # 글자 없음: 스캔 문서. 파일 이름만 색인한다
    return md, None


def _md_table(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [[c.replace("\n", " ").replace("|", "\\|").strip() for c in r] + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def read_docx(path: str) -> tuple[str, str | None]:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(path)
    except Exception as exc:
        raise ConversionError("convert.corrupt", str(exc)) from exc
    blocks: list[str] = []
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, document)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            m = re.match(r"(?:Heading|제목)\s*(\d)", style)
            if style == "Title":
                text = f"# {text}"
            elif m:
                text = f"{'#' * min(int(m.group(1)), 6)} {text}"
            elif "List" in style or "목록" in style:
                text = f"- {text}"
            blocks.append(text)
        elif tag == "tbl":
            t = Table(child, document)
            blocks.append(_md_table([[c.text for c in row.cells] for row in t.rows]))
    return "\n\n".join(b for b in blocks if b), None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def read_hwpx(path: str) -> tuple[str, str | None]:
    """HWPX 는 XML 이 든 압축 파일이다. 문단(p)마다 글자(t)를 차례로 모은다."""
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ConversionError("convert.corrupt") from exc
    names = sorted(
        (n for n in zf.namelist() if re.match(r"(?i)^contents/section\d+\.xml$", n)),
        key=lambda n: int(re.search(r"(\d+)\.xml$", n, re.I).group(1)),
    )
    if not names:
        raise ConversionError("convert.corrupt", "no section xml")
    paragraphs: list[str] = []
    for name in names:
        try:
            root = ET.fromstring(zf.read(name))
        except ET.ParseError as exc:
            raise ConversionError("convert.corrupt", str(exc)) from exc
        for p in root.iter():
            if _local(p.tag) != "p":
                continue
            text = _own_text(p).strip()
            if text:
                paragraphs.append(text)
    return "\n\n".join(paragraphs), "hwpx.plain_reader"


def _own_text(p) -> str:
    """안쪽에 든 문단(표 칸 등)의 글자는 빼고 이 문단 자신의 글자만 모은다."""
    parts: list[str] = []
    stack = list(reversed(list(p)))
    while stack:
        el = stack.pop()
        name = _local(el.tag)
        if name == "p":
            continue
        if name == "t":
            parts.append("".join(el.itertext()))
            continue
        stack.extend(reversed(list(el)))
    return "".join(parts)
