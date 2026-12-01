"""시험용 발표 자료(.pptx)·엑셀(.xlsx)을 직접 만든다(FR110·FR111). 실제 문서는 저장소에 넣지 않는다."""
import zipfile

_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_SS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _para(text: str, level: int = 0, bullet: bool = False) -> str:
    props = ""
    if level or bullet:
        props = f'<a:pPr lvl="{level}">' + ('<a:buChar char="-"/>' if bullet else "") + "</a:pPr>"
    return f"<a:p>{props}<a:r><a:t>{_esc(text)}</a:t></a:r></a:p>"


def _shape(paragraphs: list[str], ph: str | None = None) -> str:
    ph_xml = f'<p:ph type="{ph}"/>' if ph else ""
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="s"/><p:cNvSpPr/><p:nvPr>{ph_xml}</p:nvPr></p:nvSpPr><p:spPr/>'
            f'<p:txBody><a:bodyPr/>{"".join(paragraphs)}</p:txBody></p:sp>')


def _table(rows: list[list[str]]) -> str:
    trs = "".join("<a:tr>" + "".join(f"<a:tc><a:txBody><a:bodyPr/>{_para(c)}</a:txBody></a:tc>" for c in r) + "</a:tr>"
                  for r in rows)
    return ("<p:graphicFrame><a:graphic><a:graphicData><a:tbl><a:tblGrid/>"
            f"{trs}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>")


def make_pptx(path: str, slides: list[dict], media_bytes: int = 0, file_order: list[int] | None = None,
              sections: bool = False) -> None:
    """slides: [{"title": 글|None, "body": [글 | (글, 수준, 글머리표)], "table": [[칸]], "notes": 글|None}].

    file_order 로 slideN.xml 번호와 보이는 순서를 일부러 어긋나게 한다(보이는 i번째 = slide{file_order[i]}.xml).
    media_bytes 는 ppt/media 에 압축하지 않은 더미 영상 항목을 넣는다.
    sections 는 PowerPoint 가 "구역"을 나눈 파일에 넣는 확장 목록을 더한다: 그 안에도 sldId 가 있지만 r:id 가 없다.
    """
    order = file_order or list(range(1, len(slides) + 1))
    ns = f'xmlns:a="{_NS_A}" xmlns:p="{_NS_P}" xmlns:r="{_NS_R}"'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        ids = "".join(f'<p:sldId id="{256 + i}" r:id="rId{i + 10}"/>' for i in range(len(slides)))
        ext = ""
        if sections:
            p14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
            inner = "".join(f'<p14:sldId id="{256 + i}"/>' for i in range(len(slides)))
            ext = (f'<p:extLst><p:ext uri="{{521415D9-36F7-43E2-AB2F-B90AF26B5E84}}"><p14:sectionLst xmlns:p14="{p14}">'
                   f'<p14:section name="기본 구역" id="{{00000000-0000-0000-0000-000000000001}}">'
                   f'<p14:sldIdLst>{inner}</p14:sldIdLst></p14:section></p14:sectionLst></p:ext></p:extLst>')
        z.writestr("ppt/presentation.xml",
                   f'<?xml version="1.0"?><p:presentation {ns}><p:sldIdLst>{ids}</p:sldIdLst>{ext}</p:presentation>')
        rels = "".join(f'<Relationship Id="rId{i + 10}" Type="{_NS_R}/slide" Target="slides/slide{order[i]}.xml"/>'
                       for i in range(len(slides)))
        z.writestr("ppt/_rels/presentation.xml.rels", f'<Relationships xmlns="{_NS_PKG_REL}">{rels}</Relationships>')
        for i, spec in enumerate(slides):
            n = order[i]
            parts = []
            if spec.get("title"):
                parts.append(_shape([_para(spec["title"])], ph="title"))
            body = [b if isinstance(b, tuple) else (b, 0, False) for b in spec.get("body", [])]
            if body:
                parts.append(_shape([_para(t, lv, bu) for t, lv, bu in body], ph="body"))
            if spec.get("table"):
                parts.append(_table(spec["table"]))
            z.writestr(f"ppt/slides/slide{n}.xml",
                       f'<?xml version="1.0"?><p:sld {ns}><p:cSld><p:spTree>{"".join(parts)}</p:spTree></p:cSld></p:sld>')
            if spec.get("notes"):
                z.writestr(f"ppt/slides/_rels/slide{n}.xml.rels",
                           f'<Relationships xmlns="{_NS_PKG_REL}"><Relationship Id="rId1" Type="{_NS_R}/notesSlide" '
                           f'Target="../notesSlides/notesSlide{n}.xml"/></Relationships>')
                notes = _shape([_para(spec["notes"])], ph="body") + _shape([_para("‹#›")], ph="sldNum")
                z.writestr(f"ppt/notesSlides/notesSlide{n}.xml",
                           f'<?xml version="1.0"?><p:notes {ns}><p:cSld><p:spTree>{notes}</p:spTree></p:cSld></p:notes>')
        if media_bytes:
            info = zipfile.ZipInfo("ppt/media/movie1.mp4")
            info.compress_type = zipfile.ZIP_STORED
            z.writestr(info, b"\0" * media_bytes)


class Formula:
    def __init__(self, formula: str, value) -> None:
        self.formula, self.value = formula, value


class Date:
    def __init__(self, serial: float) -> None:
        self.serial = serial


def _col(i: int) -> str:
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def make_xlsx(path: str, sheets: list[dict], media_bytes: int = 0) -> None:
    """sheets: [{"name": 글, "rows": [[칸]], "hidden": bool}]. 칸: str | int | float | bool | Formula | Date | None."""
    strings: list[str] = []

    def sst(text: str) -> int:
        if text not in strings:
            strings.append(text)
        return strings.index(text)

    def cell(ref: str, v) -> str:
        if v is None:
            return ""
        if isinstance(v, Formula):
            if isinstance(v.value, str):
                return f'<c r="{ref}" t="str"><f>{_esc(v.formula)}</f><v>{_esc(v.value)}</v></c>'
            return f'<c r="{ref}"><f>{_esc(v.formula)}</f><v>{v.value}</v></c>'
        if isinstance(v, Date):
            return f'<c r="{ref}" s="1"><v>{v.serial}</v></c>'
        if isinstance(v, bool):
            return f'<c r="{ref}" t="b"><v>{int(v)}</v></c>'
        if isinstance(v, str):
            return f'<c r="{ref}" t="s"><v>{sst(v)}</v></c>'
        return f'<c r="{ref}"><v>{v}</v></c>'

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        sheet_tags, rels = "", ""
        for i, sh in enumerate(sheets, 1):
            state = ' state="hidden"' if sh.get("hidden") else ""
            sheet_tags += f'<sheet name="{_esc(sh["name"])}" sheetId="{i}"{state} r:id="rId{i}"/>'
            rels += f'<Relationship Id="rId{i}" Type="{_NS_R}/worksheet" Target="worksheets/sheet{i}.xml"/>'
            rows_xml = ""
            for r, row in enumerate(sh["rows"], 1):
                cells = "".join(cell(f"{_col(c)}{r}", v) for c, v in enumerate(row))
                rows_xml += f'<row r="{r}">{cells}</row>'
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       f'<?xml version="1.0"?><worksheet xmlns="{_NS_SS}"><sheetData>{rows_xml}</sheetData></worksheet>')
        z.writestr("xl/workbook.xml",
                   f'<?xml version="1.0"?><workbook xmlns="{_NS_SS}" xmlns:r="{_NS_R}"><sheets>{sheet_tags}</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{_NS_PKG_REL}">{rels}</Relationships>')
        z.writestr("xl/styles.xml", f'<?xml version="1.0"?><styleSheet xmlns="{_NS_SS}"><cellXfs count="2">'
                                    '<xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>')
        si = "".join(f'<si><t xml:space="preserve">{_esc(s)}</t></si>' for s in strings)
        z.writestr("xl/sharedStrings.xml", f'<?xml version="1.0"?><sst xmlns="{_NS_SS}">{si}</sst>')
        if media_bytes:
            info = zipfile.ZipInfo("xl/media/movie1.mp4")
            info.compress_type = zipfile.ZIP_STORED
            z.writestr(info, b"\0" * media_bytes)
