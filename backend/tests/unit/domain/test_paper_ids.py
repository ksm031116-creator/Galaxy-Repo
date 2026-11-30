"""논문 주소에서 식별자 뽑기 (FR80). 모두 손으로 쓴 예다."""
import pytest

from app.domain.paper_ids import (
    arxiv_doi, clean_doi, extract_meta_tags, normalize_input, parse_arxiv_id, parse_paper_url, ref_from_meta,
)


@pytest.mark.parametrize("url,aid,ver", [
    ("https://arxiv.org/abs/2401.00001", "2401.00001", None),
    ("https://arxiv.org/abs/2401.00001v3", "2401.00001", 3),
    ("http://www.arxiv.org/abs/2401.12345", "2401.12345", None),
    ("https://arxiv.org/pdf/2401.00001", "2401.00001", None),
    ("https://arxiv.org/pdf/2401.00001v2.pdf", "2401.00001", 2),
    ("https://arxiv.org/pdf/2401.00001.pdf", "2401.00001", None),
    ("https://export.arxiv.org/abs/2401.00001?context=cs", "2401.00001", None),
    ("https://arxiv.org/abs/hep-th/9901001", "hep-th/9901001", None),
    ("https://arxiv.org/abs/hep-th/9901001v2", "hep-th/9901001", 2),
    ("https://arxiv.org/abs/math.GT/0309136", "math.GT/0309136", None),
    ("https://arxiv.org/html/2401.00001v1", "2401.00001", 1),
    ("arxiv:2401.00001v1", "2401.00001", 1),
])
def test_arxiv_urls(url, aid, ver):
    ref = parse_paper_url(url)
    assert (ref.arxiv_id, ref.arxiv_version) == (aid, ver) and ref.doi is None


@pytest.mark.parametrize("url", [
    "https://arxiv.org/", "https://arxiv.org/abs/", "https://arxiv.org/abs/not-an-id",
    "https://arxiv.org/abs/24011.00001", "https://arxiv.org/list/cs.AI/recent", "", "not a url", "https://[bad",
])
def test_malformed_arxiv_or_garbage_gives_empty_ref(url):
    assert not parse_paper_url(url).has_identifier


@pytest.mark.parametrize("url,doi", [
    ("https://doi.org/10.1038/nature14539", "10.1038/nature14539"),
    ("http://dx.doi.org/10.1038/NATURE14539", "10.1038/nature14539"),
    ("doi:10.1145/3292500.3330701", "10.1145/3292500.3330701"),
    ("DOI: 10.1145/3292500.3330701", "10.1145/3292500.3330701"),
    ("10.1145/3292500.3330701", "10.1145/3292500.3330701"),
    ("https://doi.org/10.1002/(SICI)1097-4571(199806)49:8<693::AID-ASI4>3.0.CO;2-O",
     "10.1002/(sici)1097-4571(199806)49:8<693::aid-asi4>3.0.co;2-o"),
    ("https://doi.org/10.1002/%28SICI%291097-4571%28199806%2949%3A8%3C693%3A%3AAID-ASI4%3E3.0.CO%3B2-O",
     "10.1002/(sici)1097-4571(199806)49:8<693::aid-asi4>3.0.co;2-o"),
    ("https://doi.org/10.1038/nature14539?utm_source=x#section", "10.1038/nature14539"),
    ("https://dl.acm.org/doi/10.1145/3292500.3330701", "10.1145/3292500.3330701"),
    ("https://dl.acm.org/doi/pdf/10.1145/3292500.3330701", "10.1145/3292500.3330701"),
    ("https://link.springer.com/content/pdf/10.1007/s00000-000-0000-0.pdf", "10.1007/s00000-000-0000-0"),
    ("https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0000001", "10.1371/journal.pone.0000001"),
])
def test_doi_forms(url, doi):
    assert parse_paper_url(url).doi == doi


def test_trailing_punctuation_is_dropped_but_balanced_parens_stay():
    assert clean_doi("10.1000/abc.") == "10.1000/abc"
    assert clean_doi("10.1000/abc),") == "10.1000/abc"
    assert clean_doi("10.1000/(abc)") == "10.1000/(abc)"


@pytest.mark.parametrize("bad", [None, "", "10.1/short", "11.1000/abc", "doi:", "10.1000/"])
def test_clean_doi_rejects_bad_forms(bad):
    assert clean_doi(bad) is None


def test_arxiv_doi_gives_arxiv_id():
    ref = parse_paper_url("https://doi.org/10.48550/arXiv.2401.00001")
    assert ref.arxiv_id == "2401.00001" and ref.doi == arxiv_doi("2401.00001")


def test_normalize_input_makes_urls():
    assert normalize_input("doi:10.1000/xyz") == "https://doi.org/10.1000/xyz"
    assert normalize_input("arxiv:2401.00001v2") == "https://arxiv.org/abs/2401.00001v2"
    assert normalize_input("https://example.com/a") == "https://example.com/a"


def test_parse_arxiv_id():
    assert parse_arxiv_id("2401.00001v10") == ("2401.00001", 10)
    assert parse_arxiv_id("arXiv:2401.0001") == ("2401.0001", None)
    assert parse_arxiv_id("nope") is None


HTML = """<html><head>
<meta name="citation_title" content="  A Study of Things  ">
<meta name="citation_author" content="Kim, A.">
<meta name="citation_author" content="Lee, B.">
<meta name="citation_doi" content="doi:10.1000/Study.1">
<meta name="citation_pdf_url" content="https://example.org/files/study.pdf">
<meta name="citation_publication_date" content="2023/05/01">
<meta name="citation_journal_title" content="Journal of Things">
<meta name="citation_arxiv_id" content="arXiv:2301.00002v2">
<meta name="description" content="ignored"></head><body>x</body></html>"""


def test_meta_tags_to_ref():
    ref = ref_from_meta(extract_meta_tags(HTML))
    assert ref.doi == "10.1000/study.1" and ref.arxiv_id == "2301.00002" and ref.arxiv_version == 2
    assert ref.pdf_url == "https://example.org/files/study.pdf" and ref.title == "A Study of Things"
    assert ref.authors == ("Kim, A.", "Lee, B.") and ref.year == 2023 and ref.venue == "Journal of Things"


def test_meta_tags_missing_or_broken_html():
    assert not ref_from_meta(extract_meta_tags("<html><body>nothing")).has_identifier
    assert not ref_from_meta(extract_meta_tags("<meta name='citation_doi' content=''><<<")).has_identifier
    assert not ref_from_meta(extract_meta_tags("")).has_identifier
