"""통합 테스트용: db 컨테이너 안에 시험용 데이터베이스를 만들고, 표를 만든 뒤, 끝나면 지운다."""
import os
import uuid

import psycopg
import pytest
from psycopg import sql

from app.adapters.outbound.postgres.migrate import upgrade_to_head


def _admin_url() -> str:
    url = os.environ.get("TEST_ADMIN_DATABASE_URL")
    if not url:
        pytest.skip("TEST_ADMIN_DATABASE_URL is not set (run: scripts/test.sh integration)")
    return url


@pytest.fixture(scope="session")
def database_url():
    admin = _admin_url()
    name = "test_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.rsplit("/", 1)[0] + "/" + name
    yield url
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.fixture(scope="session")
def migrated_url(database_url):
    upgrade_to_head(database_url)
    return database_url


@pytest.fixture
def conn(migrated_url):
    with psycopg.connect(migrated_url) as c:
        yield c
        c.rollback()
