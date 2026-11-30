"""논문 정보 조회(arXiv, OpenAlex, Semantic Scholar)와 PDF 내려받기. 모든 요청은 SafeWebFetcher 를 지난다.

개인 정보를 보내지 않는다: 이메일 주소·계정 이름 없음, User-Agent 는 `galaxy-archive/0.1`.
이메일을 요구하는 서비스(Crossref polite pool, Unpaywall)는 쓰지 않는다.
arXiv 는 3초에 한 번, 연결 하나(작업 줄이 한 번에 하나만 돌므로 자연히 한 연결)다.
"""
import json
import threading
import time
from collections.abc import Callable
from urllib.parse import quote, urlsplit

from app.application.ports.ingest import FetchError
from app.application.ports.papers import CatalogError, DownloadedPdf
from app.domain.paper_records import PaperInfo, parse_arxiv_atom, parse_openalex, parse_semantic_scholar

USER_AGENT = "galaxy-archive/0.1"
ARXIV_INTERVAL_SECONDS = 3.0
API_MAX_BYTES = 2 * 1024 * 1024
_XML = ("application/atom+xml", "application/xml", "text/xml")
_JSON = ("application/json",)
_PDF = ("application/pdf", "application/x-pdf", "application/octet-stream", "binary/octet-stream")
S2_FIELDS = "title,year,venue,authors,externalIds,openAccessPdf,isOpenAccess,abstract"


class Throttle:
    """앞 요청에서 interval 초가 지나기 전에는 기다린다."""

    def __init__(self, interval: float, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._interval, self._clock, self._sleep = interval, clock, sleep
        self._last: float | None = None
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            if self._last is not None:
                gap = self._interval - (self._clock() - self._last)
                if gap > 0:
                    self._sleep(gap)
            self._last = self._clock()


def _is_arxiv(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host == "arxiv.org" or host.endswith(".arxiv.org")


class HttpPaperCatalog:
    def __init__(self, fetcher, arxiv_throttle: Throttle) -> None:
        self._fetcher = fetcher
        self._arxiv = arxiv_throttle

    def _get(self, url: str, accept: str, types: tuple[str, ...]) -> bytes | None:
        """본문. 404 는 None. 속도 제한(429)·서버 오류·시간 초과는 CatalogError."""
        if _is_arxiv(url):
            self._arxiv.wait()
        try:
            res = self._fetcher.fetch_resource(url, accept=accept, allowed_types=types, max_bytes=API_MAX_BYTES,
                                               user_agent=USER_AGENT)
        except FetchError as exc:
            raise CatalogError("paper.source_unavailable", exc.code) from exc
        if res.status == 404:
            res.file.close()
            return None
        if res.status != 200:
            res.file.close()
            code = "paper.rate_limited" if res.status == 429 else "paper.source_unavailable"
            raise CatalogError(code, f"http {res.status}")
        return res.read_all()

    def arxiv(self, arxiv_id: str) -> PaperInfo | None:
        body = self._get(f"https://export.arxiv.org/api/query?id_list={quote(arxiv_id, safe='/')}&max_results=1",
                         "application/atom+xml", _XML)
        return parse_arxiv_atom(body.decode("utf-8", "replace")) if body else None

    def openalex(self, doi: str) -> PaperInfo | None:
        return self._json(f"https://api.openalex.org/works/doi:{quote(doi, safe='/:()')}", parse_openalex)

    def semantic_scholar(self, identifier: str) -> PaperInfo | None:
        return self._json(f"https://api.semanticscholar.org/graph/v1/paper/{quote(identifier, safe=':/()')}"
                          f"?fields={S2_FIELDS}", parse_semantic_scholar)

    def _json(self, url: str, parse) -> PaperInfo | None:
        body = self._get(url, "application/json", _JSON)
        if body is None:
            return None
        try:
            return parse(json.loads(body))
        except ValueError as exc:
            raise CatalogError("paper.source_unavailable", "bad json") from exc


class HttpPdfDownloader:
    def __init__(self, fetcher, arxiv_throttle: Throttle) -> None:
        self._fetcher = fetcher
        self._arxiv = arxiv_throttle

    def download(self, url: str, limit: int) -> DownloadedPdf:
        if _is_arxiv(url):
            self._arxiv.wait()
        res = self._fetcher.fetch_resource(url, accept="application/pdf,*/*;q=0.5", allowed_types=_PDF,
                                           max_bytes=limit, user_agent=USER_AGENT)
        if res.status != 200:
            res.file.close()
            raise FetchError("fetch.failed", f"http {res.status}")
        res.file.seek(0, 2)
        size = res.file.tell()
        res.file.seek(0)
        return DownloadedPdf(res.final_url, res.file, size)
