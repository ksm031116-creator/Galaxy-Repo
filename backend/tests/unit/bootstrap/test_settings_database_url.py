"""데이터베이스 주소의 퍼센트 인코딩과 연결 시간 제한 (코드 리뷰)."""
from urllib.parse import urlsplit

import psycopg

from app.bootstrap import container as container_module
from app.bootstrap.settings import load_settings


def test_password_with_reserved_characters_still_points_at_the_db_host():
    s = load_settings({"POSTGRES_USER": "ga user", "POSTGRES_PASSWORD": "p@ss/w:rd#1", "POSTGRES_HOST": "db"})
    parts = urlsplit(s.database_url)
    assert parts.hostname == "db" and parts.port == 5432 and parts.path == "/galaxy"
    assert parts.username == "ga%20user" and parts.password == "p%40ss%2Fw%3Ard%231"


def test_explicit_database_url_is_used_as_is():
    assert load_settings({"DATABASE_URL": "postgresql://a:b@h/d"}).database_url == "postgresql://a:b@h/d"


def test_default_connection_has_a_timeout(monkeypatch):
    seen = {}

    def fake_connect(url, **kwargs):
        seen.update(kwargs)
        raise psycopg.OperationalError("down")

    monkeypatch.setattr(container_module.psycopg, "connect", fake_connect)
    c = container_module.Container(load_settings({}))
    assert c.database_is_up() is False
    assert seen["connect_timeout"] == container_module.CONNECT_TIMEOUT <= 10
