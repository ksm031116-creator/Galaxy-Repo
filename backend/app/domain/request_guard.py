"""요청 검사 규칙 (설계 §2.3, §10.1). 순수 판단만 한다. HTTP 는 모른다."""
from dataclasses import dataclass

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

BAD_HOST = "request.bad_host"
BAD_ORIGIN = "request.bad_origin"
MISSING_HEADER = "request.missing_header"


@dataclass(frozen=True)
class GuardPolicy:
    allowed_hosts: frozenset[str]  # 예: {"127.0.0.1:8000", "localhost:8000"} (소문자)
    extra_origins: frozenset[str]  # 개발용 허용 주소. 기본은 비어 있다
    required_header_value: str  # X-Requested-With 에 있어야 하는 값


@dataclass(frozen=True)
class RequestFacts:
    method: str
    host: str | None
    origin: str | None
    requested_with: str | None


@dataclass(frozen=True)
class Decision:
    allowed: bool
    code: str | None = None


def decide(facts: RequestFacts, policy: GuardPolicy) -> Decision:
    host = (facts.host or "").lower()
    if host not in policy.allowed_hosts:
        return Decision(False, BAD_HOST)
    if facts.method.upper() in SAFE_METHODS:
        return Decision(True)
    if facts.origin not in (f"http://{host}", *policy.extra_origins):
        return Decision(False, BAD_ORIGIN)
    if facts.requested_with != policy.required_header_value:
        return Decision(False, MISSING_HEADER)
    return Decision(True)
