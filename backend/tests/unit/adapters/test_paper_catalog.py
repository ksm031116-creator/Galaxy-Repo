"""논문 조회·PDF 내려받기 어댑터. 응답은 손으로 쓴 예이고(실제 서비스를 부르지 않는다) 안전 가져오기를 그대로 지난다."""
import httpx
import pytest

from app.adapters.outbound.papers.catalog import HttpPaperCatalog, HttpPdfDownloader, Throttle
from app.adapters.outbound.web_fetch.fetcher import SafeWebFetcher
from app.application.ports.ingest import FetchError
from app.application.ports.papers import CatalogError

PUBLIC = "93.184.216.34"
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"><entry>
<id>http://arxiv.org/abs/2401.00001v1</id><title>T</title><published>2024-01-01T00:00:00Z</published>
<author><name>A</name></author></entry></feed>"""


def make(handler, resolve=None, **kw):
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    table = resolve or {}
    return SafeWebFetcher(resolver=lambda h: table.get(h, [PUBLIC]), client=client, **kw)


class Clock:
    def __init__(self):
        self.t, self.slept = 0.0, []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def catalog(handler, clock=None, **kw):
    c = clock or Clock()
    th = Throttle(3.0, c.now, c.sleep)
    return HttpPaperCatalog(make(handler, **kw), th), HttpPdfDownloader(make(handler, **kw), th), c


def test_arxiv_request_has_no_personal_info_and_generic_agent():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, text=ATOM, headers={"content-type": "application/atom+xml"})

    cat, _, _ = catalog(handler)
    info = cat.arxiv("2401.00001")
    assert info.arxiv_id == "2401.00001"
    r = seen[0]
    assert r.headers["user-agent"] == "galaxy-archive/0.1" and "mailto" not in str(r.url) and "@" not in str(r.url)
    assert r.headers["host"] == "export.arxiv.org" and "id_list=2401.00001" in str(r.url)
    assert not {"authorization", "cookie", "x-api-key"} & set(r.headers)


def test_arxiv_calls_wait_three_seconds_between_requests():
    def handler(req):
        return httpx.Response(200, text=ATOM, headers={"content-type": "application/atom+xml"})

    cat, dl, clock = catalog(handler)
    cat.arxiv("2401.00001")
    clock.t += 1.0  # 1초 뒤 또 부르면 2초를 더 기다린다
    cat.arxiv("2401.00002")
    assert clock.slept == [2.0]


def test_non_arxiv_hosts_are_not_throttled():
    def handler(req):
        return httpx.Response(200, json={"title": "T"})

    cat, _, clock = catalog(handler)
    cat.openalex("10.1000/x")
    cat.openalex("10.1000/y")
    assert clock.slept == []


def test_openalex_url_escapes_doi_and_404_means_none():
    seen = []

    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(404, json={"error": "nf"})

    cat, _, _ = catalog(handler)
    assert cat.openalex("10.1002/(sici)1097<x>;2-o") is None
    assert seen[0].endswith("doi:10.1002/(sici)1097%3Cx%3E%3B2-o")  # 특수 문자는 인코딩된다
    assert "mailto" not in seen[0]


@pytest.mark.parametrize("status,code", [(429, "paper.rate_limited"), (500, "paper.source_unavailable"),
                                         (503, "paper.source_unavailable"), (403, "paper.source_unavailable")])
def test_rate_limits_and_server_errors_raise_catalog_error(status, code):
    cat, _, _ = catalog(lambda r: httpx.Response(status, text="no"))
    with pytest.raises(CatalogError) as e:
        cat.semantic_scholar("DOI:10.1000/x")
    assert e.value.code == code


def test_bad_json_and_wrong_content_type_are_catalog_errors():
    cat, _, _ = catalog(lambda r: httpx.Response(200, text="{oops", headers={"content-type": "application/json"}))
    with pytest.raises(CatalogError):
        cat.openalex("10.1/x")
    cat2, _, _ = catalog(lambda r: httpx.Response(200, text="<html>", headers={"content-type": "text/html"}))
    with pytest.raises(CatalogError):
        cat2.openalex("10.1/x")


def test_catalog_to_private_address_is_blocked():
    called = []
    cat, _, _ = catalog(lambda r: called.append(r) or httpx.Response(200, json={}),
                        resolve={"api.openalex.org": ["10.0.0.9"]})
    with pytest.raises(CatalogError):
        cat.openalex("10.1/x")
    assert not called


# --- PDF ---
def pdf_response(body=b"%PDF-1.4 data", ctype="application/pdf"):
    return httpx.Response(200, content=body, headers={"content-type": ctype})


def test_download_returns_file_and_size():
    _, dl, _ = catalog(lambda r: pdf_response())
    got = dl.download("https://repo.example/p.pdf", 1000)
    assert got.size == 13 and got.file.read(4) == b"%PDF"


def test_download_redirect_to_private_address_is_blocked():
    def handler(req):
        if req.headers["host"] == "repo.example":
            return httpx.Response(302, headers={"location": "http://internal.example/p.pdf"})
        return pdf_response()

    _, dl, _ = catalog(handler, resolve={"internal.example": ["192.168.1.5"]})
    with pytest.raises(FetchError) as e:
        dl.download("https://repo.example/p.pdf", 1000)
    assert e.value.code == "fetch.blocked"


def test_download_html_login_page_is_rejected():
    _, dl, _ = catalog(lambda r: httpx.Response(200, text="<html>login</html>", headers={"content-type": "text/html"}))
    with pytest.raises(FetchError) as e:
        dl.download("https://pub.example/p.pdf", 1000)
    assert e.value.code == "fetch.failed"


def test_download_oversize_by_header_and_by_stream():
    _, dl, _ = catalog(lambda r: pdf_response(b"%PDF" + b"x" * 5000))
    with pytest.raises(FetchError) as e:
        dl.download("https://repo.example/p.pdf", 1000)
    assert e.value.code == "fetch.too_large"

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            yield b"%PDF"
            yield b"x" * 2000

    _, dl2, _ = catalog(lambda r: httpx.Response(200, stream=Stream(), headers={"content-type": "application/pdf"}))
    with pytest.raises(FetchError) as e2:
        dl2.download("https://repo.example/p.pdf", 1000)
    assert e2.value.code == "fetch.too_large"


@pytest.mark.parametrize("status", [401, 403, 404, 500])
def test_download_error_status_fails(status):
    _, dl, _ = catalog(lambda r: httpx.Response(status, text="x"))
    with pytest.raises(FetchError):
        dl.download("https://repo.example/p.pdf", 1000)


def test_download_timeout_code():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    _, dl, _ = catalog(handler)
    with pytest.raises(FetchError) as e:
        dl.download("https://repo.example/p.pdf", 1000)
    assert e.value.code == "fetch.timeout"
