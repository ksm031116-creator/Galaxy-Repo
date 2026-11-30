"""백업 HTTP(소유자 전용), 복원 명령, 논문 HTTP."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.cli.restore import run
from app.adapters.inbound.http import papers, versions
from app.adapters.inbound.http.app import create_app
from app.application.audit.writer import Actor
from app.application.backup.service import BackupService
from app.application.errors import AppError
from app.application.papers.service import PaperIntake
from app.application.ports.backup import BackupInfo, RestoreResult
from app.bootstrap.container import Container
from app.bootstrap.settings import load_settings
from tests.unit.fakes import Store
from tests.unit.fakes_lane import LaneUow
from datetime import datetime, timezone

H = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}


class FakeArchiver:
    def __init__(self):
        self.restored = []

    def list(self):
        return [BackupInfo("backup-20261201-0130.tar.gz", 1234, datetime(2026, 12, 1, 1, 30, tzinfo=timezone.utc))]

    def create(self):
        return self.list()[0]

    def restore(self, archive):
        if archive == "bad":
            raise AppError("backup.invalid")
        self.restored.append(archive)
        return RestoreResult(archive, 2)


def client(actor):
    store = Store()
    uow = lambda: LaneUow(store)  # noqa: E731
    c = Container(load_settings({}), connect=lambda: None)
    archiver = FakeArchiver()
    for name, obj in (("current_actor", lambda: actor), ("paper_intake", PaperIntake(uow)),
                      ("backup_service", BackupService(uow, archiver)),
                      ("version_service", None), ("related_service", None)):
        c.provide(name, obj)
    return TestClient(create_app(c, [papers]), base_url="http://127.0.0.1:8000"), store, archiver


OWNER = Actor("user", 1, "owner")


def test_backup_list_and_request_for_owner():
    c, store, _ = client(OWNER)
    r = c.get("/api/admin/backups", headers={"host": H["host"]})
    assert r.status_code == 200 and r.json()["items"] == [
        {"name": "backup-20261201-0130.tar.gz", "size_bytes": 1234, "created_at": "2026-12-01T01:30:00Z"}]
    r = c.post("/api/admin/backups", headers=H)
    assert r.status_code == 202 and r.json()["job_id"] == store.jobs[0]["id"] and store.jobs[0]["kind"] == "backup"
    assert store.audit[0]["action"] == "backup.requested"


def test_backup_is_owner_only_once_roles_exist():
    member = SimpleNamespace(kind="user", account_id=2, login_id="kim", on_behalf_of=None, role="member")
    c, store, _ = client(member)
    assert c.get("/api/admin/backups", headers={"host": H["host"]}).status_code == 403
    r = c.post("/api/admin/backups", headers=H)
    assert r.status_code == 403 and r.json()["error"]["code"] == "auth.forbidden" and not store.jobs
    owner_with_role = SimpleNamespace(kind="user", account_id=1, login_id="o", on_behalf_of=None, role="owner")
    assert client(owner_with_role)[0].get("/api/admin/backups", headers={"host": H["host"]}).status_code == 200


def test_backup_post_needs_the_request_header():
    c, _, _ = client(OWNER)
    assert c.post("/api/admin/backups", headers={"host": H["host"]}).status_code == 403


def test_papers_post_contract():
    c, store, _ = client(OWNER)
    r = c.post("/api/papers", headers=H, json={"url": "https://arxiv.org/abs/2401.00001"})
    assert r.status_code == 201 and r.json()["document"]["kind"] == "paper"
    assert c.post("/api/papers", headers=H, json={"url": "nope"}).json()["error"]["code"] == "url.invalid"
    assert c.post("/api/papers", headers=H, json={"url": "http://10.0.0.1/a"}).json()["error"]["code"] == "url.blocked"
    assert c.post("/api/papers", headers=H, json={}).status_code == 400


# --- 복원 명령 ---
def test_cli_restore_warns_and_requires_confirmation():
    arch = FakeArchiver()
    svc = SimpleNamespace(restore=arch.restore)
    out = []
    assert run(["a.tar.gz"], svc, ask=lambda p: "no", out=out.append) == 1 and arch.restored == []
    assert "사라지" in out[0]
    assert run(["a.tar.gz"], svc, ask=lambda p: "restore", out=out.append) == 0 and arch.restored == ["a.tar.gz"]


def test_cli_restore_yes_flag_failure_and_usage():
    arch = FakeArchiver()
    svc = SimpleNamespace(restore=arch.restore)
    out = []
    assert run(["x", "--yes"], svc, ask=lambda p: pytest.fail("no prompt"), out=out.append) == 0
    assert run(["bad", "--yes"], svc, out=out.append) == 2 and "backup.invalid" in out[-1]
    assert run([], svc, out=out.append) == 64 and run(["a", "--force"], svc, out=out.append) == 64


def test_service_restore_writes_audit_entry():
    store = Store()
    svc = BackupService(lambda: LaneUow(store), FakeArchiver())
    svc.restore("a.tar.gz")
    assert store.audit[-1]["action"] == "backup.restored" and store.audit[-1]["detail"]["name"] == "a.tar.gz"
