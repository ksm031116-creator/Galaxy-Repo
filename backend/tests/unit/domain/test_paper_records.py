"""조회 응답 읽기. 아래 예시는 각 서비스 공개 문서를 보고 손으로 쓴 것이다(실제로 받은 응답이 아니다)."""
from app.domain.paper_records import (
    PaperInfo, info_markdown, is_pdf, merge_info, parse_arxiv_atom, parse_openalex, parse_semantic_scholar,
)

# 손으로 씀: arXiv API(Atom) 형식
ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <title>ArXiv Query</title>
  <entry>
    <id>http://arxiv.org/abs/2401.00001v2</id>
    <published>2024-01-01T10:00:00Z</published>
    <title>Sample   Paper
      About Things</title>
    <summary>  We study things.
 Results follow. </summary>
    <author><name>Alice Kim</name></author>
    <author><name>Bob Lee</name></author>
    <arxiv:doi>10.1000/Sample.2024</arxiv:doi>
    <arxiv:journal_ref>J. Things 3 (2024)</arxiv:journal_ref>
    <link href="http://arxiv.org/pdf/2401.00001v2" rel="related" type="application/pdf" title="pdf"/>
  </entry>
</feed>"""

# 손으로 씀: 없는 ID 에 대한 오류 항목
ARXIV_ERROR = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<id>http://arxiv.org/api/errors#incorrect_id_format_for_9999</id><title>Error</title></entry></feed>"""

# 손으로 씀: OpenAlex works 형식(일부 칸만)
OPENALEX = {
    "id": "https://openalex.org/W1", "doi": "https://doi.org/10.1000/sample.2024", "title": "Sample Paper",
    "publication_year": 2024,
    "authorships": [{"author": {"display_name": "Alice Kim"}}, {"author": {"display_name": "Bob Lee"}}],
    "primary_location": {"source": {"display_name": "Journal of Things"}, "landing_page_url": "https://pub.example/1"},
    "open_access": {"is_oa": True, "oa_status": "gold"},
    "best_oa_location": {"is_oa": True, "pdf_url": "https://repo.example/sample.pdf", "license": "cc-by",
                         "landing_page_url": "https://repo.example/sample"},
    "abstract_inverted_index": {"We": [0], "study": [1], "things.": [2]},
}

# 손으로 씀: Semantic Scholar Graph API 형식
S2 = {"paperId": "abc", "title": "Sample Paper", "year": 2024, "venue": "J. Things",
      "authors": [{"authorId": "1", "name": "Alice Kim"}],
      "externalIds": {"DOI": "10.1000/Sample.2024", "ArXiv": "2401.00001"},
      "openAccessPdf": {"url": "https://s2.example/p.pdf", "status": "GREEN", "license": "CCBY"},
      "isOpenAccess": True, "abstract": "We study things."}


def test_arxiv_atom_is_read():
    p = parse_arxiv_atom(ARXIV_ATOM)
    assert p.title == "Sample Paper About Things" and p.authors == ("Alice Kim", "Bob Lee") and p.year == 2024
    assert p.arxiv_id == "2401.00001" and p.doi == "10.1000/sample.2024" and p.venue == "J. Things 3 (2024)"
    assert p.pdf_url == "https://arxiv.org/pdf/2401.00001" and p.open_access and p.abstract == "We study things. Results follow."


def test_arxiv_error_entry_and_garbage_mean_not_found():
    assert parse_arxiv_atom(ARXIV_ERROR) is None
    assert parse_arxiv_atom("<feed xmlns='http://www.w3.org/2005/Atom'></feed>") is None
    assert parse_arxiv_atom("<<<not xml") is None


def test_openalex_best_open_access_location():
    p = parse_openalex(OPENALEX)
    assert p.doi == "10.1000/sample.2024" and p.pdf_url == "https://repo.example/sample.pdf" and p.license == "cc-by"
    assert p.open_access and p.venue == "Journal of Things" and p.abstract == "We study things."


def test_openalex_closed_work_has_no_pdf():
    closed = {**OPENALEX, "open_access": {"is_oa": False}, "best_oa_location": None}
    p = parse_openalex(closed)
    assert p.pdf_url is None and not p.open_access and p.title == "Sample Paper"


def test_openalex_garbage():
    assert parse_openalex(None) is None and parse_openalex({}) is None and parse_openalex([1]) is None
    assert parse_openalex({"title": "T", "authorships": None, "best_oa_location": "x"}).title == "T"


def test_semantic_scholar():
    p = parse_semantic_scholar(S2)
    assert p.pdf_url == "https://s2.example/p.pdf" and p.arxiv_id == "2401.00001" and p.doi == "10.1000/sample.2024"
    none = parse_semantic_scholar({**S2, "openAccessPdf": None, "isOpenAccess": False})
    assert none.pdf_url is None and not none.open_access
    assert parse_semantic_scholar({"error": "x"}) is None


def test_merge_fills_gaps_and_takes_open_access_from_later_source():
    a = PaperInfo(title="T", authors=(), year=None, doi="d")
    b = PaperInfo(title="X", authors=("A",), year=2020, pdf_url="https://x/p.pdf", open_access=True, license="mit")
    m = merge_info(a, b)
    assert m.title == "T" and m.authors == ("A",) and m.year == 2020 and m.pdf_url == "https://x/p.pdf" and m.open_access
    assert merge_info(None, b) is b and merge_info(a, None) is a


def test_pdf_magic():
    assert is_pdf(b"%PDF-1.7") and not is_pdf(b"<html>") and not is_pdf(b"")


def test_info_markdown_without_abstract():
    md = info_markdown(PaperInfo(title="T", authors=("A", "B"), year=2020, doi="10.1/x"))
    assert md.startswith("# T") and "- Authors: A, B" in md and "Abstract" not in md
