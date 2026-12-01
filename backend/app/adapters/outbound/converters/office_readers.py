"""발표 자료(.pptx)·엑셀(.xlsx) 읽기 (FR110·FR111). 자식 프로그램(child.py) 안에서만 불린다.

둘 다 XML 이 든 ZIP 이다. 영상·그림이 든 큰 파일도 있으므로 파일 전체를 올리지 않고,
글이 든 XML 항목만 하나씩 읽는다(표준 라이브러리 zipfile + xml.etree, 새 의존성 없음).
"""
import datetime
import posixpath
import re
import zipfile
from xml.etree import ElementTree as ET

from app.adapters.outbound.converters.readers import _local, _md_table
from app.application.ports.ingest import ConversionError

MAX_ROWS = 200
MAX_COLS = 30
_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _open(path: str) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ConversionError("convert.corrupt") from exc


def _parse(zf: zipfile.ZipFile, name: str):
    try:
        with zf.open(name) as f:
            return ET.parse(f).getroot()
    except KeyError as exc:
        raise ConversionError("convert.corrupt", f"missing {name}") from exc
    except (ET.ParseError, zipfile.BadZipFile) as exc:
        raise ConversionError("convert.corrupt", str(exc)) from exc


def _resolve(base_dir: str, target: str) -> str:
    return target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(base_dir, target))


def _relationships(zf: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """part 의 관계 표: {Id: (종류 끝부분, 대상 전체 경로)}. 관계 파일이 없으면 빈 표."""
    d, base = posixpath.split(part)
    rels = f"{d}/_rels/{base}.rels" if d else f"_rels/{base}.rels"
    try:
        root = _parse(zf, rels)
    except ConversionError:
        return {}
    out = {}
    for r in root:
        if r.get("TargetMode") == "External":
            continue
        out[r.get("Id")] = (r.get("Type", "").rsplit("/", 1)[-1], _resolve(d, r.get("Target", "")))
    return out


# --- pptx ---
def _para_text(p) -> str:
    parts = []
    for el in p.iter():
        name = _local(el.tag)
        if name == "t":
            parts.append(el.text or "")
        elif name == "br":
            parts.append(" ")
    return "".join(parts).strip()


def _para_line(p) -> tuple[bool, str] | None:
    text = _para_text(p)
    if not text:
        return None
    props = next((c for c in p if _local(c.tag) == "pPr"), None)
    level = int(props.get("lvl", "0")) if props is not None and (props.get("lvl") or "0").isdigit() else 0
    bullet = level > 0 or (props is not None and any(_local(c.tag) in ("buChar", "buAutoNum") for c in props))
    return (True, "  " * level + "- " + text) if bullet else (False, text)


def _join_lines(lines: list[tuple[bool, str]]) -> str:
    out = ""
    for i, (is_list, text) in enumerate(lines):
        out += ("" if i == 0 else "\n" if is_list and lines[i - 1][0] else "\n\n") + text
    return out


def _placeholder(sp) -> str | None:
    for el in sp.iter():
        if _local(el.tag) == "ph":
            return el.get("type") or "body"
    return None


def _walk(node, shapes: list, tables: list) -> None:
    """글상자(sp)와 표(tbl)를 화면에 나온 순서대로 모은다. 그룹 안쪽도 본다."""
    for child in node:
        name = _local(child.tag)
        if name == "sp":
            shapes.append(("sp", child))
        elif name == "graphicFrame":
            tbl = next((e for e in child.iter() if _local(e.tag) == "tbl"), None)
            if tbl is not None:
                shapes.append(("tbl", tbl))
        elif name == "grpSp":
            _walk(child, shapes, tables)
        elif name == "AlternateContent":
            choice = next((c for c in child if _local(c.tag) == "Choice"), None) or next(iter(child), None)
            if choice is not None:
                _walk(choice, shapes, tables)


def _slide_parts(root) -> tuple[str | None, list[str]]:
    tree = next((e for e in root.iter() if _local(e.tag) == "spTree"), None)
    shapes: list = []
    if tree is not None:
        _walk(tree, shapes, [])
    title: str | None = None
    blocks: list[str] = []
    for kind, el in shapes:
        if kind == "tbl":
            rows = [[" ".join(filter(None, (_para_text(p) for p in tc.iter() if _local(p.tag) == "p")))
                     for tc in tr if _local(tc.tag) == "tc"] for tr in el if _local(tr.tag) == "tr"]
            md = _md_table(rows)
            if md:
                blocks.append(md)
            continue
        ph = _placeholder(el)
        if ph in ("sldNum", "dt", "ftr", "sldImg", "hdr"):
            continue
        lines = [ln for p in el.iter() if _local(p.tag) == "p" and (ln := _para_line(p))]
        if not lines:
            continue
        if ph in ("title", "ctrTitle") and title is None:
            title = " ".join(t.lstrip("- ").strip() for _, t in lines)
        else:
            blocks.append(_join_lines(lines))
    return title, blocks


def _notes_text(zf: zipfile.ZipFile, slide_part: str) -> str:
    for kind, target in _relationships(zf, slide_part).values():
        if kind == "notesSlide":
            root = _parse(zf, target)
            tree = next((e for e in root.iter() if _local(e.tag) == "spTree"), None)
            shapes: list = []
            if tree is not None:
                _walk(tree, shapes, [])
            texts = []
            for k, el in shapes:
                if k == "sp" and _placeholder(el) == "body":
                    texts += [t for p in el.iter() if _local(p.tag) == "p" and (t := _para_text(p))]
            return " ".join(texts)
    return ""


def read_pptx(path: str) -> tuple[str, str | None]:
    zf = _open(path)
    with zf:
        pres = _parse(zf, "ppt/presentation.xml")
        rels = _relationships(zf, "ppt/presentation.xml")
        slide_parts = []
        # 슬라이드 순서는 맨 위의 sldIdLst 에만 있다. "구역"을 나눈 파일은 확장 목록(extLst) 안에도 sldId 가 있는데
        # 그것은 구역에 속한 슬라이드 표시일 뿐이고 관계 번호(r:id)가 없다. 그래서 맨 위 목록의 자식만 본다.
        id_list = next((child for child in pres if _local(child.tag) == "sldIdLst"), None)
        for sld in (id_list if id_list is not None else ()):
            if _local(sld.tag) == "sldId":
                rel = rels.get(sld.get(_REL_NS + "id"))
                if rel is None:
                    raise ConversionError("convert.corrupt", "slide relationship missing")
                slide_parts.append(rel[1])
        out = []
        for n, part in enumerate(slide_parts, 1):
            title, blocks = _slide_parts(_parse(zf, part))
            notes = _notes_text(zf, part)
            if notes:
                blocks.append(f"> 노트: {notes}")
            head = f"## 슬라이드 {n}: {title}" if title else f"## 슬라이드 {n}"
            out.append("\n\n".join([head] + blocks))
    return "\n\n".join(out), None


# --- xlsx ---
_BUILTIN_DATE_FORMATS = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


def _is_date_format(code: str) -> bool:
    code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.|\*.', "", code)
    return bool(re.search(r"[ymdhs]", code, re.I))


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        zf.getinfo("xl/sharedStrings.xml")
    except KeyError:
        return []
    out = []
    with zf.open("xl/sharedStrings.xml") as f:
        try:
            for _, el in ET.iterparse(f):
                if _local(el.tag) == "si":
                    out.append("".join(t.text or "" for t in el.iter()
                                       if _local(t.tag) == "t" and not _in_phonetic(el, t)))
                    el.clear()
        except ET.ParseError as exc:
            raise ConversionError("convert.corrupt", str(exc)) from exc
    return out


def _in_phonetic(si, t) -> bool:
    return any(_local(c.tag) == "rPh" and t in set(c.iter()) for c in si)


def _date_style_ids(zf: zipfile.ZipFile) -> set[int]:
    try:
        root = _parse(zf, "xl/styles.xml")
    except ConversionError:
        return set()
    custom = {int(n.get("numFmtId")): n.get("formatCode", "") for n in root.iter()
              if _local(n.tag) == "numFmt" and (n.get("numFmtId") or "").isdigit()}
    xfs = next((e for e in root if _local(e.tag) == "cellXfs"), None)
    out = set()
    for i, xf in enumerate(xfs if xfs is not None else []):
        fid = int(xf.get("numFmtId") or 0)
        if fid in _BUILTIN_DATE_FORMATS or (fid in custom and _is_date_format(custom[fid])):
            out.add(i)
    return out


def _number(text: str) -> str:
    try:
        v = float(text)
    except ValueError:
        return text
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return format(v, ".15g")


def _date(text: str, epoch: datetime.datetime) -> str:
    try:
        serial = float(text)
        moment = epoch + datetime.timedelta(days=serial)
    except (ValueError, OverflowError):
        return text
    if serial < 1:
        return moment.strftime("%H:%M")
    return moment.strftime("%Y-%m-%d") if serial == int(serial) else moment.strftime("%Y-%m-%d %H:%M")


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Za-z]+", ref or "")
    n = 0
    for ch in (letters.group(0).upper() if letters else ""):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _read_sheet(zf: zipfile.ZipFile, part: str, strings: list[str], date_styles: set[int],
                epoch: datetime.datetime) -> str:
    """한 시트를 줄 단위로 훑는다(전체를 메모리에 올리지 않는다). 빈 행은 건너뛴다."""
    kept: list[list[str]] = []
    total_rows = 0
    max_col = -1
    try:
        with zf.open(part) as f:
            for _, row in ET.iterparse(f):
                if _local(row.tag) != "row":
                    continue
                cells: dict[int, str] = {}
                for c in row:
                    if _local(c.tag) != "c":
                        continue
                    idx = _col_index(c.get("r", "")) if c.get("r") else (max(cells) + 1 if cells else 0)
                    text = _cell_text(c, strings, date_styles, epoch)
                    if text != "":
                        cells[idx] = text
                row.clear()
                if not cells:
                    continue
                total_rows += 1
                max_col = max(max_col, max(cells))
                if len(kept) < MAX_ROWS:
                    kept.append([cells.get(i, "") for i in range(max(cells) + 1)])
    except ET.ParseError as exc:
        raise ConversionError("convert.corrupt", str(exc)) from exc
    except KeyError as exc:
        raise ConversionError("convert.corrupt", f"missing {part}") from exc
    if not kept:
        return "(빈 시트)"
    width = min(max_col + 1, MAX_COLS)
    rows = [[c.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ") for c in r[:width]] for r in kept]
    out = _md_table(rows)
    if total_rows > MAX_ROWS:
        out += f"\n\n({total_rows}행 중 {MAX_ROWS}행만 넣었습니다)"
    if max_col + 1 > MAX_COLS:
        out += f"\n\n({max_col + 1}열 중 {MAX_COLS}열만 넣었습니다)"
    return out


def _cell_text(c, strings: list[str], date_styles: set[int], epoch: datetime.datetime) -> str:
    kind = c.get("t", "n")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in c.iter() if _local(t.tag) == "t")
    v = next((e.text or "" for e in c if _local(e.tag) == "v"), "")
    if v == "":
        return ""
    if kind == "s":
        try:
            return strings[int(v)]
        except (ValueError, IndexError):
            return ""
    if kind == "b":
        return "TRUE" if v.strip() == "1" else "FALSE"
    if kind in ("str", "e"):
        return v
    if (c.get("s") or "").isdigit() and int(c.get("s")) in date_styles:
        return _date(v, epoch)
    return _number(v)


def read_xlsx(path: str) -> tuple[str, str | None]:
    zf = _open(path)
    with zf:
        book = _parse(zf, "xl/workbook.xml")
        rels = _relationships(zf, "xl/workbook.xml")
        props = next((e for e in book.iter() if _local(e.tag) == "workbookPr"), None)
        epoch = datetime.datetime(1904, 1, 1) if props is not None and props.get("date1904") in ("1", "true") \
            else datetime.datetime(1899, 12, 30)
        strings = _shared_strings(zf)
        date_styles = _date_style_ids(zf)
        out = []
        for sheet in (e for e in book.iter() if _local(e.tag) == "sheet"):
            rel = rels.get(sheet.get(_REL_NS + "id"))
            if rel is None or rel[0] != "worksheet":
                continue  # 차트 시트 등은 글이 없다
            out.append(f"## {sheet.get('name', '')}\n\n" + _read_sheet(zf, rel[1], strings, date_styles, epoch))
    return "\n\n".join(out), None
