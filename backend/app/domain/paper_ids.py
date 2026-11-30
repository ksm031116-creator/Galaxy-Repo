"""논문 주소에서 식별자 뽑기 (FR80). 순수 규칙만 있고 네트워크는 쓰지 않는다.

- arXiv: abs / pdf / html 주소(버전 있거나 없거나), `arxiv:` 표기, 옛 형식(`hep-th/9901001`)
- DOI: doi.org 주소, `doi:` 표기, 맨 DOI, 출판사 주소 경로 안의 DOI, 10.48550/arXiv.* (arXiv 의 DOI)
- 소개 페이지: `citation_doi`, `citation_arxiv_id`, `citation_pdf_url`, `citation_title` 메타 태그
DOI 는 대소문자를 가리지 않으므로 소문자로 저장한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import parse_qsl, unquote, urlsplit

_NEW_ID = r"\d{4}\.\d{4,5}"
_OLD_ID = r"[a-z][a-z\-]*(?:\.[A-Za-z]{2})?/\d{7}"
_ARXIV = re.compile(rf"^(?P<id>{_NEW_ID}|{_OLD_ID})(?:v(?P<v>\d+))?$")
_DOI_AT = re.compile(r"10\.\d{4,9}/[^\s?#]+")
_DOI_FULL = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_DOI = re.compile(r"^10\.48550/arxiv\.(?P<id>.+)$")
_SUFFIXES = (".pdf", "/pdf", "/full", "/fulltext", "/abstract", "/epdf", "/pdfdirect")


@dataclass(frozen=True)
class PaperRef:
    arxiv_id: str | None = None
    arxiv_version: int | None = None
    doi: str | None = None
    pdf_url: str | None = None
    title: str | None = None
    authors: tuple[str, ...] = field(default_factory=tuple)
    year: int | None = None
    venue: str | None = None

    @property
    def has_identifier(self) -> bool:
        return bool(self.arxiv_id or self.doi)


def arxiv_doi(arxiv_id: str) -> str:
    return f"10.48550/arxiv.{arxiv_id.lower()}"


def arxiv_pdf_url(arxiv_id: str, version: int | None = None) -> str:
    return f"https://arxiv.org/pdf/{arxiv_id}" + (f"v{version}" if version else "")


def parse_arxiv_id(text: str) -> tuple[str, int | None] | None:
    m = _ARXIV.match((text or "").strip().removeprefix("arXiv:").removeprefix("arxiv:").strip())
    return (m.group("id"), int(m.group("v")) if m.group("v") else None) if m else None


def clean_doi(text: str | None) -> str | None:
    """DOI 글자를 정리한다. 형식이 맞지 않으면 None."""
    if not text:
        return None
    doi = unquote(text.strip())
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi, flags=re.I)
    changed = True
    while changed:
        changed = False
        for suffix in _SUFFIXES:
            if doi.lower().endswith(suffix) and _DOI_FULL.match(doi[: -len(suffix)] or "x"):
                doi, changed = doi[: -len(suffix)], True
        while doi and doi[-1] in ".,;:" or _unbalanced_close(doi):
            doi, changed = doi[:-1], True
    doi = doi.lower()
    return doi if _DOI_FULL.match(doi) else None


def _unbalanced_close(doi: str) -> bool:
    for open_, close in ("()", "[]", "<>"):
        if doi.endswith(close) and doi.count(close) > doi.count(open_):
            return True
    return False


def _ref_from_doi(doi: str | None, **extra) -> PaperRef:
    if doi is None:
        return PaperRef(**extra)
    m = _ARXIV_DOI.match(doi)
    parsed = parse_arxiv_id(m.group("id")) if m else None
    return PaperRef(doi=doi, arxiv_id=parsed[0] if parsed else None,
                    arxiv_version=parsed[1] if parsed else None, **extra)


def normalize_input(text: str) -> str:
    """`doi:10.x/y`, 맨 DOI, `arxiv:2401.00001` 같은 입력을 주소로 바꾼다. 그 밖에는 그대로."""
    t = (text or "").strip()
    if re.match(r"^doi:\s*10\.", t, re.I) or re.match(r"^10\.\d{4,9}/\S+$", t):
        doi = clean_doi(t)
        return f"https://doi.org/{doi}" if doi else t
    if re.match(r"^arxiv:", t, re.I):
        parsed = parse_arxiv_id(t)
        return f"https://arxiv.org/abs/{parsed[0]}" + (f"v{parsed[1]}" if parsed[1] else "") if parsed else t
    return t


def parse_paper_url(text: str) -> PaperRef:
    """주소에서 식별자를 뽑는다. 못 뽑으면 빈 PaperRef."""
    t = normalize_input(text)
    try:
        parts = urlsplit(t)
        host = (parts.hostname or "").lower().removeprefix("www.")
    except ValueError:
        return PaperRef()
    path = unquote(parts.path)
    if host == "arxiv.org" or host.endswith(".arxiv.org"):
        m = re.match(r"^/(?:abs|pdf|html)/(.+?)/?$", path)
        if m:
            rest = m.group(1)
            rest = rest[:-4] if rest.lower().endswith(".pdf") else rest
            parsed = parse_arxiv_id(rest)
            if parsed:
                return PaperRef(arxiv_id=parsed[0], arxiv_version=parsed[1])
        return PaperRef()
    if host in ("doi.org", "dx.doi.org"):
        return _ref_from_doi(clean_doi(path.lstrip("/")))
    found = _DOI_AT.search(path)
    if found:
        return _ref_from_doi(clean_doi(found.group(0)))
    for _, value in parse_qsl(parts.query):
        found = _DOI_AT.search(value)
        if found:
            return _ref_from_doi(clean_doi(found.group(0)))
    return PaperRef()


class _MetaCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: dict[str, list[str]] = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        d = {k.lower(): (v or "") for k, v in attrs}
        name = (d.get("name") or d.get("property") or "").lower()
        if name.startswith("citation_") and d.get("content", "").strip():
            self.tags.setdefault(name, []).append(d["content"].strip())


def extract_meta_tags(html: str) -> dict[str, list[str]]:
    collector = _MetaCollector()
    try:
        collector.feed(html or "")
        collector.close()
    except Exception:  # 깨진 HTML 은 읽은 데까지만 쓴다
        pass
    return collector.tags


def ref_from_meta(tags: dict[str, list[str]]) -> PaperRef:
    def first(name: str) -> str | None:
        return tags[name][0] if tags.get(name) else None

    doi = clean_doi(first("citation_doi"))
    ref = _ref_from_doi(doi)
    arxiv = parse_arxiv_id(first("citation_arxiv_id") or "")
    year_match = re.search(r"(19|20)\d{2}", first("citation_publication_date") or first("citation_date")
                           or first("citation_online_date") or "")
    return PaperRef(
        arxiv_id=arxiv[0] if arxiv else ref.arxiv_id, arxiv_version=arxiv[1] if arxiv else ref.arxiv_version,
        doi=doi, pdf_url=first("citation_pdf_url"), title=first("citation_title"),
        authors=tuple(tags.get("citation_author", [])), year=int(year_match.group(0)) if year_match else None,
        venue=first("citation_journal_title") or first("citation_conference_title"))
