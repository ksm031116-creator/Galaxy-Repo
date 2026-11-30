"""기사 주소 검사 규칙 (설계 §7)."""
import pytest

from app.domain.url_safety import check_url_syntax, is_public_address


@pytest.mark.parametrize("ip", ["8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_pass(ip):
    assert is_public_address(ip)


@pytest.mark.parametrize(
    "ip",
    ["0.0.0.0", "10.1.2.3", "100.64.0.1", "127.0.0.1", "169.254.169.254", "172.16.0.5", "172.31.255.255",
     "192.168.1.1", "::1", "fc00::1", "fd12::1", "fe80::1", "::ffff:127.0.0.1", "not-an-ip"],
)
def test_private_addresses_blocked(ip):
    assert not is_public_address(ip)


def test_boundary_just_outside_private_range_passes():
    assert is_public_address("172.32.0.1")
    assert is_public_address("100.128.0.1")


@pytest.mark.parametrize("url", ["https://example.com/a", "http://example.com:8080/x?y=1"])
def test_syntax_ok(url):
    assert check_url_syntax(url) is None


@pytest.mark.parametrize("url", ["", "ftp://example.com", "example.com", "http://", "javascript:alert(1)", "http://a b.com"])
def test_syntax_invalid(url):
    assert check_url_syntax(url) == "url.invalid"


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost/", "http://[::1]/", "http://10.0.0.1:5432/", "http://db.localhost/"])
def test_literal_internal_hosts_blocked(url):
    assert check_url_syntax(url) == "url.blocked"
