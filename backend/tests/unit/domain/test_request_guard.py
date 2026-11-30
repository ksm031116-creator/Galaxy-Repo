"""요청 검사 규칙 (설계 §2.3, §10.1). NFR06."""
import pytest

from app.domain.request_guard import GuardPolicy, RequestFacts, decide

POLICY = GuardPolicy(
    allowed_hosts=frozenset({"127.0.0.1:8000", "localhost:8000"}),
    extra_origins=frozenset(),
    required_header_value="galaxy-archive",
)


def facts(method="GET", host="127.0.0.1:8000", origin=None, requested_with=None):
    return RequestFacts(method=method, host=host, origin=origin, requested_with=requested_with)


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "LOCALHOST:8000"])
def test_get_with_allowed_host_passes(host):
    assert decide(facts(host=host), POLICY).allowed


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1:9999", "", "127.0.0.1", "localhost:8000.evil.com"])
def test_unexpected_host_is_rejected_even_for_get(host):
    d = decide(facts(host=host), POLICY)
    assert (d.allowed, d.code) == (False, "request.bad_host")


def test_missing_host_is_rejected():
    assert decide(facts(host=None), POLICY).code == "request.bad_host"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "post"])
def test_state_changing_same_origin_with_header_passes(method):
    f = facts(method=method, origin="http://127.0.0.1:8000", requested_with="galaxy-archive")
    assert decide(f, POLICY).allowed


def test_state_changing_localhost_origin_matches_localhost_host():
    f = facts(method="POST", host="localhost:8000", origin="http://localhost:8000", requested_with="galaxy-archive")
    assert decide(f, POLICY).allowed


@pytest.mark.parametrize("origin", [None, "null", "http://evil.example", "https://127.0.0.1:8000", "http://localhost:8000"])
def test_state_changing_with_wrong_origin_is_rejected(origin):
    # 마지막 경우: 허용된 주소지만 요청이 찾아온 주소(127.0.0.1)와 다르므로 같은 출처가 아니다
    f = facts(method="POST", origin=origin, requested_with="galaxy-archive")
    d = decide(f, POLICY)
    assert (d.allowed, d.code) == (False, "request.bad_origin")


@pytest.mark.parametrize("value", [None, "", "other"])
def test_state_changing_without_custom_header_is_rejected(value):
    f = facts(method="POST", origin="http://127.0.0.1:8000", requested_with=value)
    d = decide(f, POLICY)
    assert (d.allowed, d.code) == (False, "request.missing_header")


def test_bad_host_wins_over_other_failures():
    f = facts(method="POST", host="evil.example", origin="http://evil.example")
    assert decide(f, POLICY).code == "request.bad_host"


def test_dev_origin_allowed_only_when_configured():
    policy = GuardPolicy(POLICY.allowed_hosts, frozenset({"http://localhost:5173"}), "galaxy-archive")
    f = facts(method="POST", origin="http://localhost:5173", requested_with="galaxy-archive")
    assert decide(f, policy).allowed
    assert not decide(f, POLICY).allowed


def test_safe_methods_do_not_need_origin_or_header():
    for m in ("GET", "HEAD", "OPTIONS"):
        assert decide(facts(method=m, origin="http://evil.example"), POLICY).allowed
