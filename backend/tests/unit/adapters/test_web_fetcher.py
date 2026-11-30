"""기사 주소 가져오기의 안전장치(설계 §7, FR06): 내부망 거절, 직접 따라가는 넘겨주기, 크기 제한."""
import httpx
import pytest

from app.adapters.outbound.web_fetch.fetcher import SafeWebFetcher
from app.application.ports.ingest import FetchError

PUBLIC = "93.184.216.34"


def fetcher(handler, resolve=None, **kw):
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    table = resolve or {}
    return SafeWebFetcher(resolver=lambda host: table.get(host, [PUBLIC]), client=client, **kw)


def html_response(body="<html>ok</html>", **headers):
    return httpx.Response(200, content=body.encode(), headers={"content-type": "text/html; charset=utf-8", **headers})


def test_fetches_by_the_checked_address_keeping_host_header():
    seen = []

    def handler(req):
        seen.append(req)
        return html_response("<html>안녕</html>")

    page = fetcher(handler).fetch("https://news.example.com/a?x=1")
    assert page.html == "<html>안녕</html>" and page.final_url == "https://news.example.com/a?x=1"
    assert seen[0].url.host == PUBLIC and seen[0].headers["host"] == "news.example.com"
    assert seen[0].extensions.get("sni_hostname") == "news.example.com"


@pytest.mark.parametrize("ip", ["10.0.0.5", "172.17.0.2", "127.0.0.1", "169.254.169.254", "192.168.0.1", "::1", "fd00::1"])
def test_name_resolving_to_internal_address_is_blocked_and_never_requested(ip):
    called = []
    f = fetcher(lambda r: called.append(r) or html_response(), resolve={"evil.example.com": [ip]})
    with pytest.raises(FetchError) as e:
        f.fetch("http://evil.example.com/")
    assert e.value.code == "fetch.blocked" and not called


def test_all_resolved_addresses_must_be_public():
    f = fetcher(lambda r: html_response(), resolve={"mixed.example.com": [PUBLIC, "10.0.0.1"]})
    with pytest.raises(FetchError) as e:
        f.fetch("http://mixed.example.com/")
    assert e.value.code == "fetch.blocked"


def test_unresolvable_name_fails():
    f = fetcher(lambda r: html_response(), resolve={"nx.example.com": []})
    with pytest.raises(FetchError) as e:
        f.fetch("http://nx.example.com/")
    assert e.value.code == "fetch.failed"


def test_redirect_is_followed_manually_with_check_each_time():
    def handler(req):
        if req.headers["host"] == "a.example.com":
            return httpx.Response(302, headers={"location": "https://b.example.com/final"})
        return html_response("<html>final</html>")

    page = fetcher(handler).fetch("https://a.example.com/")
    assert page.final_url == "https://b.example.com/final" and "final" in page.html


def test_redirect_to_internal_address_is_blocked():
    def handler(req):
        return httpx.Response(302, headers={"location": "http://internal.example.com/secret"})

    f = fetcher(handler, resolve={"internal.example.com": ["10.1.1.1"]})
    with pytest.raises(FetchError) as e:
        f.fetch("http://a.example.com/")
    assert e.value.code == "fetch.blocked"


def test_redirect_to_literal_internal_ip_is_blocked():
    f = fetcher(lambda r: httpx.Response(301, headers={"location": "http://127.0.0.1:5432/"}))
    with pytest.raises(FetchError) as e:
        f.fetch("http://a.example.com/")
    assert e.value.code == "fetch.blocked"


def test_three_redirects_ok_fourth_rejected():
    def make(n):
        def handler(req):
            hops = int(req.url.path.strip("/") or 0)
            if hops < n:
                return httpx.Response(302, headers={"location": f"/{hops + 1}"})
            return html_response()
        return handler

    assert fetcher(make(3)).fetch("http://a.example.com/")
    with pytest.raises(FetchError) as e:
        fetcher(make(4)).fetch("http://a.example.com/")
    assert e.value.code == "fetch.failed"


def test_body_over_limit_is_rejected():
    f = fetcher(lambda r: html_response("x" * 101), max_bytes=100)
    with pytest.raises(FetchError) as e:
        f.fetch("http://a.example.com/")
    assert e.value.code == "fetch.too_large"
    assert fetcher(lambda r: html_response("x" * 100), max_bytes=100).fetch("http://a.example.com/")


def test_declared_content_length_over_limit_is_rejected_early():
    f = fetcher(lambda r: html_response("x", **{"content-length": "999999"}), max_bytes=100)
    with pytest.raises(FetchError) as e:
        f.fetch("http://a.example.com/")
    assert e.value.code == "fetch.too_large"


def test_http_error_and_non_html():
    with pytest.raises(FetchError) as e:
        fetcher(lambda r: httpx.Response(404)).fetch("http://a.example.com/")
    assert e.value.code == "fetch.failed"
    with pytest.raises(FetchError):
        fetcher(lambda r: httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})).fetch("http://a.example.com/")


def test_timeout_maps_to_code():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(FetchError) as e:
        fetcher(handler).fetch("http://a.example.com/")
    assert e.value.code == "fetch.timeout"


def test_invalid_and_literal_internal_urls_never_resolve():
    f = fetcher(lambda r: html_response())
    for url, code in [("ftp://a.com/", "fetch.blocked"), ("http://127.0.0.1/", "fetch.blocked"), ("http://localhost/", "fetch.blocked")]:
        with pytest.raises(FetchError) as e:
            f.fetch(url)
        assert e.value.code == code


def test_euc_kr_page_is_decoded():
    body = "<html>한글 기사</html>".encode("cp949")
    f = fetcher(lambda r: httpx.Response(200, content=body, headers={"content-type": "text/html"}))
    assert "한글 기사" in f.fetch("http://a.example.com/").html
