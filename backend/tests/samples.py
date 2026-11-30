"""시험용 문서를 직접 만든다(실제 문서는 커밋하지 않는다). 한국어 글자를 넣는다."""
import zipfile

KOREAN = "브랜드 리뉴얼 사례를 정리한 문서입니다. 소비자 조사 결과와 디자인 변경 과정을 다룹니다. " * 5


def make_pdf(path: str, text: str = KOREAN, pages: int = 1) -> None:
    import pymupdf

    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((50, 72), f"Brand case study page {i + 1}", fontsize=14)
        page.insert_textbox(pymupdf.Rect(50, 100, 540, 780), text, fontname="korea", fontsize=11)
    doc.save(path)


def make_blank_pdf(path: str) -> None:
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)


def make_docx(path: str) -> None:
    import docx

    d = docx.Document()
    d.add_heading("브랜드 리뉴얼", level=1)
    d.add_paragraph("첫 문단입니다. 소비자 조사 결과를 설명합니다. " * 6)
    d.add_heading("사례", level=2)
    d.add_paragraph("항목 하나", style="List Bullet")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "이름", "값"
    t.cell(1, 0).text, t.cell(1, 1).text = "색상", "파랑"
    d.save(path)


_NS = ('xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
       'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
       'xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
       'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core"')


def make_hwpx(path: str, paragraphs: list[str] | None = None, with_table: bool = True) -> None:
    paragraphs = paragraphs or ["한글 문서 첫 문단입니다.", "두 번째 문단: 브랜드 리뉴얼 사례를 정리했습니다."]
    body = "".join(
        f'<hp:p id="{i}" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0"><hp:t>{t}</hp:t></hp:run></hp:p>'
        for i, t in enumerate(paragraphs))
    if with_table:
        cell = lambda txt: (f'<hp:tc><hp:subList><hp:p id="9" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0">'  # noqa: E731
                            f'<hp:t>{txt}</hp:t></hp:run></hp:p></hp:subList></hp:tc>')
        body += ('<hp:p id="20" paraPrIDRef="0" styleIDRef="0"><hp:run charPrIDRef="0"><hp:tbl rowCnt="1" colCnt="2">'
                 f'<hp:tr>{cell("표머리")}{cell("표값")}</hp:tr></hp:tbl></hp:run></hp:p>')
    section = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><hs:sec {_NS}>{body}</hs:sec>'
    header = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><hh:head {_NS} version="1.4" secCnt="1"></hh:head>'
    hpf = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/" version="" unique-identifier="" id="">'
           '<opf:manifest><opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
           '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/></opf:manifest>'
           '<opf:spine><opf:itemref idref="header"/><opf:itemref idref="section0"/></opf:spine></opf:package>')
    container = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<ocf:rootfiles><ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
                 '</ocf:rootfiles></ocf:container>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container)
        z.writestr("Contents/content.hpf", hpf)
        z.writestr("Contents/header.xml", header)
        z.writestr("Contents/section0.xml", section)


def make_zip_bomb(path: str, name: str = "bomb.docx", entries: int = 1, size_each: int = 250 * 1024 * 1024) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i in range(entries):
            z.writestr(f"word/part{i}.xml", b"0" * size_each)
