"""accounts 모드에서 새 주소들: 로그인 없으면 401, 팀원은 백업에 403, 소유자는 통과."""
import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.http import audit, auth, documents, health, papers, reads, trash, versions
from app.adapters.inbound.http.app import create_app
from app.application.audit.writer import Actor
from app.application.backup.service import BackupService
from app.application.documents.change_sets import ChangeSetService
from app.application.documents.related import RelatedService
from app.application.documents.service import DocumentService
from app.application.documents.versions import VersionService
from app.application.ingest.intake import IntakeService
from app.application.papers.service import PaperIntake
from app.bootstrap.container import Container
from app.bootstrap.features import accounts as accounts_feature
from app.bootstrap.settings import load_settings
from tests.unit.accounts_fakes import AccStore, AccountsUow, FakeClock, FakeCodes, FakeHasher, FakeTokens
from tests.unit.adapters.test_accounts_http import BASE, POST, FakeConn, finish_setup, member_client, post
from tests.unit.adapters.test_backup_http_cli import FakeArchiver
from tests.unit.fakes import FakeBlobs


class World:
    def __init__(self):
        self.store = AccStore("setup_pending")
        blobs = FakeBlobs()
        c = Container(load_settings({}), connect=lambda: FakeConn())
        uow = lambda: AccountsUow(self.store)  # noqa: E731
        c.uow = uow
        c.provide("blob_store", blobs)
        c.provide("current_actor", lambda: Actor(kind="user", account_id=1, login_id="owner"))
        c.provide("intake_service", IntakeService(uow, blobs))
        c.provide("document_service", DocumentService(uow, blobs))
        c.provide("version_service", VersionService(uow))
        c.provide("change_set_service", ChangeSetService(uow))
        c.provide("related_service", RelatedService(uow, lambda: "m"))
        c.provide("paper_intake", PaperIntake(uow))
        c.provide("backup_service", BackupService(uow, FakeArchiver()))
        for name in ("category_queries", "galaxy_queries", "status_queries"):
            c.provide(name, None)
        accounts_feature.wire(c, environ={"GA_AUTH_MODE": "accounts"}, hasher=FakeHasher(), tokens=FakeTokens(),
                              clock=FakeClock(), code_source=FakeCodes("ABCDEFGHJKMNPQRS"))
        self.app = create_app(c, [health, documents, auth, audit, trash, versions, papers])

    def client(self):
        return TestClient(self.app, base_url="http://127.0.0.1:8000")


@pytest.mark.parametrize("method,path", [("post", "/api/papers"), ("get", "/api/documents/1/versions"),
                                         ("get", "/api/documents/1/versions/1"), ("get", "/api/documents/1/related"),
                                         ("post", "/api/documents/1/versions/1/restore"),
                                         ("get", "/api/admin/backups"), ("post", "/api/admin/backups"),
                                         ("get", "/api/change-sets"), ("post", "/api/change-sets/1/revert")])
def test_unauthenticated_requests_get_401(method, path):
    c = World().client()
    r = c.request(method, path, headers=POST, json={"url": "https://arxiv.org/abs/2401.00001"} if method == "post" else None)
    assert r.status_code == 401 and r.json()["error"]["code"] == "auth.required"


def test_member_is_forbidden_on_backups_but_owner_is_not(capsys):
    w = World()
    owner, _ = finish_setup(w, capsys)
    kim, _ = member_client(w, owner)
    r = post(kim, "/api/admin/backups")
    assert r.status_code == 403 and r.json() == {"error": {"code": "auth.forbidden", "detail": {}}}
    assert kim.get("/api/admin/backups", headers=BASE).status_code == 403
    assert post(owner, "/api/admin/backups").status_code == 202
    assert owner.get("/api/admin/backups", headers=BASE).status_code == 200
    assert post(kim, "/api/papers", {"url": "https://arxiv.org/abs/2401.00001"}).status_code == 201
