"""기사 주소 검사 규칙 (설계서 §7). 순수 판단만 한다. 이름 풀이(DNS)는 어댑터가 한다.

- http/https 만 받는다.
- 숫자 주소는 공개된 주소(`is_global`)이면서 막힌 범위(내부망 등)가 아닐 때만 통과한다.
- `check_url_syntax` 는 주소를 받는 순간의 검사다(문법 + 숫자로 적힌 내부 주소 + localhost).
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

INVALID = "url.invalid"
BLOCKED = "url.blocked"

_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
        "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7", "fe80::/10",
    )
)


def is_public_address(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if any(ip in net for net in _BLOCKED_NETWORKS):
        return False
    return ip.is_global


def check_url_syntax(url: str) -> str | None:
    """None 이면 통과, 아니면 오류 코드(`url.invalid` | `url.blocked`)."""
    text = (url or "").strip()
    if not text or any(ch.isspace() for ch in text):
        return INVALID
    try:
        parts = urlsplit(text)
        host = parts.hostname
        parts.port  # noqa: B018  잘못된 포트는 여기서 ValueError
    except ValueError:
        return INVALID
    if parts.scheme not in ("http", "https") or not host:
        return INVALID
    if host == "localhost" or host.endswith(".localhost"):
        return BLOCKED
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return None  # 이름은 가져올 때 풀어서 다시 검사한다
    return None if is_public_address(host) else BLOCKED
