"""논문 정보 조회 결과(arXiv, OpenAlex, Semantic Scholar)를 읽는 순수 규칙 (FR80~82).

응답 모양은 각 서비스의 공개 문서를 따른다. 값이 없거나 모양이 달라도 None 을 돌려줄 뿐 예외를 내지 않는다.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace

from app.domain.paper_ids import arxiv_pdf_url, clean_doi, parse_arxiv_id

PDF_MAGIC = b"%PDF"
_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXIV_NS = "{http://arxiv.org/schemas/atom}"


@dataclass(frozen=True)
class PaperInfo:
    title: str | None = None
    authors: tuple[str, ...] = field(default_factory=tuple)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    landing_url: str | None = None
    pdf_url: str | None = None  # 무료 공개본 PDF 위치(없으면 None)
    open_access: bool = False
    license: str | None = None
    abstract: str | None = None
    source: str | None = None


def merge_info(primary: PaperInfo | None, extra: PaperInfo | None) -> PaperInfo | None:
    """primary 에 없는 칸만 extra 로 채운다. 무료 공개본 정보는 있는 쪽을 쓴다."""
    if primary is None or extra is None:
        return primary or extra
    values = {}
    for name in ("title", "year", "venue", "doi", "arxiv_id", "landing_url", "license", "abstract"):
        if getattr(primary, name) in (None, ""):
            values[name] = getattr(extra, name)
    if not primary.authors:
        values["authors"] = extra.authors
    if not primary.pdf_url and extra.pdf_url:
        values.update(pdf_url=extra.pdf_url, open_access=True, license=primary.license or extra.license)
    elif extra.open_access and not primary.open_access:
        values["open_access"] = True
    return replace(primary, **values)


def _text(value: str | None) -> str | None:
    cleaned = re.sub(r"\s+", " ", value or "").strip()
    return cleaned or None


def _year(value) -> int | None:
    m = re.match(r"(\d{4})", str(value or ""))
    return int(m.group(1)) if m else None


def parse_arxiv_atom(xml_text: str) -> PaperInfo | None:
    """arXiv API(Atom) 응답. 없는 ID 는 오류 항목 하나가 오므로 /abs/ 주소가 아니면 없는 것으로 본다."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    for entry in root.findall(f"{_ATOM}entry"):
        entry_id = _text(entry.findtext(f"{_ATOM}id")) or ""
        m = re.search(r"arxiv\.org/abs/(.+)$", entry_id)
        parsed = parse_arxiv_id(m.group(1)) if m else None
        if not parsed:
            continue
        authors = tuple(a for a in (_text(n.findtext(f"{_ATOM}name")) for n in entry.findall(f"{_ATOM}author")) if a)
        return PaperInfo(
            title=_text(entry.findtext(f"{_ATOM}title")), authors=authors,
            year=_year(entry.findtext(f"{_ATOM}published")),
            venue=_text(entry.findtext(f"{_ARXIV_NS}journal_ref")) or "arXiv",
            doi=clean_doi(entry.findtext(f"{_ARXIV_NS}doi")), arxiv_id=parsed[0],
            landing_url=f"https://arxiv.org/abs/{parsed[0]}", pdf_url=arxiv_pdf_url(parsed[0]),
            open_access=True, abstract=_text(entry.findtext(f"{_ATOM}summary")), source="arxiv")
    return None


def _inverted_abstract(index) -> str | None:
    if not isinstance(index, dict) or not index:
        return None
    slots: dict[int, str] = {}
    for word, positions in index.items():
        for pos in positions if isinstance(positions, list) else []:
            if isinstance(pos, int):
                slots[pos] = word
    return _text(" ".join(slots[i] for i in sorted(slots))) if slots else None


def parse_openalex(data) -> PaperInfo | None:
    """`GET https://api.openalex.org/works/doi:...` 응답. 가장 좋은 무료 공개 위치(best_oa_location)를 쓴다."""
    if not isinstance(data, dict) or not (data.get("title") or data.get("display_name")):
        return None
    best = data.get("best_oa_location") if isinstance(data.get("best_oa_location"), dict) else {}
    oa = data.get("open_access") if isinstance(data.get("open_access"), dict) else {}
    primary = data.get("primary_location") if isinstance(data.get("primary_location"), dict) else {}
    source = primary.get("source") if isinstance(primary.get("source"), dict) else {}
    authors = tuple(a for a in (
        _text(((x or {}).get("author") or {}).get("display_name")) for x in data.get("authorships") or []) if a)
    pdf = best.get("pdf_url") if oa.get("is_oa", bool(best)) else None
    return PaperInfo(
        title=_text(data.get("title") or data.get("display_name")), authors=authors,
        year=_year(data.get("publication_year")), venue=_text(source.get("display_name")),
        doi=clean_doi(data.get("doi")), landing_url=best.get("landing_page_url") or primary.get("landing_page_url"),
        pdf_url=pdf or None, open_access=bool(oa.get("is_oa") or pdf), license=best.get("license"),
        abstract=_inverted_abstract(data.get("abstract_inverted_index")), source="openalex")


def parse_semantic_scholar(data) -> PaperInfo | None:
    """`GET https://api.semanticscholar.org/graph/v1/paper/...` 응답(openAccessPdf 포함)."""
    if not isinstance(data, dict) or not data.get("title"):
        return None
    ext = data.get("externalIds") if isinstance(data.get("externalIds"), dict) else {}
    oa = data.get("openAccessPdf") if isinstance(data.get("openAccessPdf"), dict) else {}
    arxiv = parse_arxiv_id(str(ext.get("ArXiv") or ""))
    authors = tuple(a for a in (_text((x or {}).get("name")) for x in data.get("authors") or []) if a)
    return PaperInfo(
        title=_text(data.get("title")), authors=authors, year=_year(data.get("year")),
        venue=_text(data.get("venue")), doi=clean_doi(ext.get("DOI")), arxiv_id=arxiv[0] if arxiv else None,
        pdf_url=oa.get("url") or None, open_access=bool(oa.get("url") or data.get("isOpenAccess")),
        license=oa.get("license"), abstract=_text(data.get("abstract")), source="semantic_scholar")


def paper_file_name(info: PaperInfo) -> str:
    """내려받은 PDF 에 붙일 이름. 경로 문자를 쓰지 않는다."""
    base = f"arXiv-{info.arxiv_id}" if info.arxiv_id else info.doi or info.title or "paper"
    stem = re.sub(r"[^A-Za-z0-9._\-]+", "_", base)[:80].strip("._")
    return (stem or "paper") + ".pdf"


def is_pdf(head: bytes) -> bool:
    return head[:4] == PDF_MAGIC


def info_markdown(info: PaperInfo, landing_url: str | None = None) -> str:
    """PDF 가 없을 때 검색·정리에 쓸 글. 소개 정보와 초록만 담는다."""
    lines = [f"# {info.title or landing_url or 'Untitled paper'}", ""]
    for label, value in (("Authors", ", ".join(info.authors)), ("Year", info.year), ("Venue", info.venue),
                         ("DOI", info.doi), ("arXiv", info.arxiv_id), ("Link", info.landing_url or landing_url)):
        if value:
            lines.append(f"- {label}: {value}")
    if info.abstract:
        lines += ["", "## Abstract", "", info.abstract]
    return "\n".join(lines) + "\n"
