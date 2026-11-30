"""기사 주소 가져오기(WebFetcher). 설계 §7의 안전장치:
- 이름을 숫자 주소로 바꾼 결과가 **모두** 공개 주소일 때만, 검사한 바로 그 주소로 접속한다.
- 넘겨주기(redirect)는 직접 최대 3번 따라가며 매번 같은 검사를 한다.
- 5MB, 15초.
"""
import socket
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from app.application.ports.ingest import FetchedPage, FetchError
from app.domain.url_safety import check_url_syntax, is_public_address

MAX_BYTES = 5 * 1024 * 1024
TIMEOUT_SECONDS = 15.0
MAX_REDIRECTS = 3
_HTML_TYPES = ("text/html", "application/xhtml+xml", "text/plain")


def system_resolver(host: str) -> list[str]:
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)})
    except socket.gaierror:
        return []


class SafeWebFetcher:
    def __init__(self, resolver: Callable[[str], list[str]] = system_resolver, client: httpx.Client | None = None,
                 max_bytes: int = MAX_BYTES, timeout: float = TIMEOUT_SECONDS) -> None:
        self._resolve = resolver
        self._client = client or httpx.Client(timeout=timeout, follow_redirects=False)
        self._max = max_bytes

    def fetch(self, url: str) -> FetchedPage:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            if check_url_syntax(current) is not None:
                raise FetchError("fetch.blocked")
            parts = urlsplit(current)
            ip = self._checked_address(parts.hostname)
            target = urlunsplit((parts.scheme, _netloc(ip, parts.port), parts.path or "/", parts.query, ""))
            headers = {"Host": parts.netloc, "User-Agent": "galaxy-archive/1.0", "Accept": "text/html,*/*;q=0.5"}
            try:
                with self._client.stream("GET", target, headers=headers,
                                         extensions={"sni_hostname": parts.hostname}) as resp:
                    if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                        current = urljoin(current, resp.headers["location"])
                        continue
                    return FetchedPage(current, self._read(resp))
            except httpx.TimeoutException as exc:
                raise FetchError("fetch.timeout") from exc
            except httpx.HTTPError as exc:
                raise FetchError("fetch.failed", str(exc)) from exc
        raise FetchError("fetch.failed", "too many redirects")

    def _checked_address(self, host: str) -> str:
        addresses = self._resolve(host)
        if not addresses:
            if _is_ip_literal(host):
                addresses = [host]
            else:
                raise FetchError("fetch.failed", "name did not resolve")
        if not all(is_public_address(a) for a in addresses):
            raise FetchError("fetch.blocked")
        return addresses[0]

    def _read(self, resp: httpx.Response) -> str:
        if resp.status_code >= 400:
            raise FetchError("fetch.failed", f"http {resp.status_code}")
        ctype = resp.headers.get("content-type", "text/html").split(";")[0].strip().lower()
        if ctype not in _HTML_TYPES:
            raise FetchError("fetch.failed", f"content-type {ctype}")
        declared = resp.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > self._max:
            raise FetchError("fetch.too_large")
        body = bytearray()
        for block in resp.iter_bytes():
            body.extend(block)
            if len(body) > self._max:
                raise FetchError("fetch.too_large")
        return _decode(bytes(body), resp.charset_encoding)


def _decode(body: bytes, charset: str | None) -> str:
    for enc in ([charset] if charset else []) + ["utf-8", "cp949"]:
        try:
            return body.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return body.decode("utf-8", "replace")


def _is_ip_literal(host: str) -> bool:
    import ipaddress

    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _netloc(ip: str, port: int | None) -> str:
    host = f"[{ip}]" if ":" in ip else ip
    return f"{host}:{port}" if port else host
