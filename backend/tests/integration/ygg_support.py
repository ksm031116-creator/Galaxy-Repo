"""Yggdrasil 통합 시험 공통: 시험마다 새 데이터베이스, 진짜 앱 + worker + 가짜 Embedder + 대본 가짜 claude."""
import os
import uuid

import psycopg
import pytest
from psycopg import sql

from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings
from tests.integration.test_full_flow_e2e import GET, POST, make_system, q  # noqa: F401


class Ygg:
    pass


def fresh_url() -> tuple[str, str]:
    admin = os.environ.get("TEST_ADMIN_DATABASE_URL")
    if not admin:
        pytest.skip("TEST_ADMIN_DATABASE_URL is not set (run: scripts/test.sh integration)")
    name = "test_ygg_" + uuid.uuid4().hex[:10]
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return admin, admin.rsplit("/", 1)[0] + "/" + name


def drop(admin: str, url: str) -> None:
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(url.rsplit("/", 1)[1])))


@pytest.fixture
def ygg(tmp_path, monkeypatch):
    admin, url = fresh_url()
    upgrade_to_head(url)
    monkeypatch.setenv("BACKUPS_DIR", str(tmp_path / "backups"))
    client, worker, claude, drain = make_system(url, tmp_path, monkeypatch, token=True)
    y = Ygg()
    y.url, y.client, y.worker, y.claude, y.drain, y.tmp = url, client, worker, claude, drain, tmp_path
    y.container = build_container(load_settings({"DATABASE_URL": url, "ORIGINALS_DIR": str(tmp_path / "orig"),
                                                 "MODELS_DIR": str(tmp_path / "m")}))
    y.originals = tmp_path / "orig"
    y.q = lambda query, *p: q(url, query, *p)
    y.upload = lambda name, data: _upload(client, name, data)
    y.settle = lambda: _settle(drain)
    yield y
    drop(admin, url)


def _upload(client, name, data):
    r = client.post("/api/documents/files", files=[("files", (name, data, "application/octet-stream"))], headers=POST)
    assert r.status_code == 200, r.text
    return r.json()["items"][0]["document"]["id"]


def _settle(drain):
    """변환 줄과 AI 줄이 더 할 일이 없을 때까지 번갈아 돈다."""
    for _ in range(10):
        if drain(0) + drain(1) == 0:
            return
