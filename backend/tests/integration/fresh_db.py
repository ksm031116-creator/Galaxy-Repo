"""저장(commit)까지 하는 시험을 위한 모듈 전용 시험용 데이터베이스.

같은 세션의 공용 시험용 데이터베이스(conftest의 migrated_url)에 소유자 줄 같은 것을 남기면
"처음 켤 때 소유자를 만든다" 같은 다른 테스트가 흔들린다. 그래서 따로 만들고 끝나면 지운다.
"""
import os
import uuid

import psycopg
import pytest
from psycopg import sql

from app.adapters.outbound.postgres.migrate import upgrade_to_head


@pytest.fixture(scope="module")
def own_db_url():
    admin = os.environ.get("TEST_ADMIN_DATABASE_URL")
    if not admin:
        pytest.skip("TEST_ADMIN_DATABASE_URL is not set (run: scripts/test.sh integration)")
    name = "test_ai_" + uuid.uuid4().hex[:10]
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.rsplit("/", 1)[0] + "/" + name
    upgrade_to_head(url)
    yield url
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
