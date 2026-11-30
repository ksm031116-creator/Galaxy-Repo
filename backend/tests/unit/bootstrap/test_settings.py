"""설정 읽기 (bootstrap)."""
from app.bootstrap.settings import load_settings


def test_defaults_when_env_is_empty():
    s = load_settings({})
    assert s.owner_login_id == "owner"
    assert s.public_port == 8000
    assert s.dev_allowed_origins == frozenset()
    assert s.database_url.startswith("postgresql://")
    assert "@db:5432/" in s.database_url


def test_database_url_is_built_from_postgres_parts():
    s = load_settings({"POSTGRES_USER": "u", "POSTGRES_PASSWORD": "p", "POSTGRES_DB": "d", "POSTGRES_HOST": "h"})
    assert s.database_url == "postgresql://u:p@h:5432/d"


def test_explicit_database_url_wins():
    assert load_settings({"DATABASE_URL": "postgresql://x/y"}).database_url == "postgresql://x/y"


def test_owner_login_id_from_env_and_blank_falls_back():
    assert load_settings({"OWNER_LOGIN_ID": "sam"}).owner_login_id == "sam"
    assert load_settings({"OWNER_LOGIN_ID": "  "}).owner_login_id == "owner"


def test_guard_policy_allows_loopback_hosts_for_public_port():
    p = load_settings({"API_PUBLIC_PORT": "8123"}).guard_policy()
    assert p.allowed_hosts == frozenset({"127.0.0.1:8123", "localhost:8123"})
    assert p.required_header_value == "galaxy-archive"


def test_dev_origins_are_comma_separated():
    s = load_settings({"DEV_ALLOWED_ORIGINS": "http://localhost:5173, http://127.0.0.1:5173"})
    assert s.dev_allowed_origins == frozenset({"http://localhost:5173", "http://127.0.0.1:5173"})
    assert s.guard_policy().extra_origins == s.dev_allowed_origins


def test_token_presence_is_recorded_but_value_never_stored():
    s = load_settings({"CLAUDE_CODE_OAUTH_TOKEN": "secret-value"})
    assert s.claude_token_present is True
    assert "secret-value" not in repr(s)
    assert load_settings({"CLAUDE_CODE_OAUTH_TOKEN": ""}).claude_token_present is False
    assert load_settings({}).claude_token_present is False


def test_forbidden_ai_credentials_are_listed_by_name_only():
    s = load_settings({"ANTHROPIC_API_KEY": "sk-x", "ANTHROPIC_AUTH_TOKEN": "t"})
    assert s.forbidden_ai_env == ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
    assert "sk-x" not in repr(s)
    assert load_settings({"ANTHROPIC_API_KEY": ""}).forbidden_ai_env == ()
